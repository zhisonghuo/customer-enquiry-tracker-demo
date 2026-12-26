"""Send a made-up test email as a customer or as the team. Only the demo's own mailboxes can receive one.

  python tools/send_test.py emma new --subject "Lunch" --text "Could you cater a lunch for 60 people?"
  python tools/send_test.py team reply --subject "Lunch" --text "Please find our proposal below."
  python tools/send_test.py emma reply --subject "Lunch" --text "Please go ahead." --new-subject "Booking"

A reply answers the newest email in the sender's Inbox whose subject contains --subject. The email is sent by a
temporary flow, which is deleted afterwards.
"""
from __future__ import annotations

import argparse
import base64
import html
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import TemporaryFlow, connector  # noqa: E402

SENDERS = {"emma": "CUSTOMER_EMMA", "oakline": "CUSTOMER_OAKLINE", "lucia": "CUSTOMER_LUCIA", "team": "MAILBOX", "colleague": "OWNER_UPN"}
OWN = (*SENDERS.values(), "TEAM_MEMBER_UPN", "TEAM_LEAD_UPN", "OWNER_UPN")
MANUAL = {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {"type": "object", "properties": {}, "required": []}}}}
OUTLOOK = "shared_office365"


def resolve(text: str, settings: dict[str, str]) -> str:
    """Turn emma, oakline, lucia, team, member and lead into their addresses."""
    names = {**SENDERS, "member": "TEAM_MEMBER_UPN", "lead": "TEAM_LEAD_UPN"}
    return ";".join(settings[names[part]] if part in names else part for part in addresses(text))


def addresses(text: str) -> list[str]:
    return [a.strip().lower() for a in text.split(";") if a.strip()]


def check_recipients(text: str, settings: dict[str, str]) -> None:
    own = {settings[key].lower() for key in OWN if settings.get(key)}
    wanted = addresses(text)
    if not wanted or not set(wanted) <= own:
        raise ValueError("test emails go only to the demo's own mailboxes; nothing was sent")


def steps(settings: dict[str, str], sender: str, kind: str, subject: str, text: str, to: str = "", cc: str = "", new_subject: str = "", attachment: str = "") -> dict:
    box, body = settings[SENDERS[sender]], "<p>" + html.escape(text).replace("\n", "<br>") + "</p>"
    if kind == "new":
        to = to or (settings["MAILBOX"] if sender != "team" else "")
        check_recipients(f"{to};{cc}", settings)
        extra = {"emailMessage/Cc": cc} if cc else {}
        if attachment:
            extra["emailMessage/Attachments"] = [{"Name": attachment, "ContentBytes": base64.b64encode(b"Made-up test file.").decode()}]
        return {"Send": connector(OUTLOOK, "SendEmailV2", {"emailMessage/From": box, "emailMessage/To": to, "emailMessage/Subject": subject, "emailMessage/Body": body, **extra})}
    find = connector(OUTLOOK, "GetEmailsV3", {"mailboxAddress": box, "folderPath": "Inbox", "fetchOnlyUnread": False, "includeAttachments": False, "subjectFilter": subject, "top": 1})
    extra = {"replyParameters/Subject": new_subject} if new_subject else {}
    return {"Find": find, "Send": connector(OUTLOOK, "ReplyToV3", {
        "messageId": "@first(outputs('Find')?['body/value'])?['id']", "mailboxAddress": box, "replyParameters/Body": body, "replyParameters/ReplyAll": False, **extra}, {"Find": ["Succeeded"]})}


def send(dv: Dataverse, sender: str, kind: str, subject: str, text: str, **more) -> str:
    """Send one email and return the time it was sent (UTC)."""
    with TemporaryFlow(dv, "TEMP - Send test email", MANUAL, steps(dv.settings, sender, kind, subject, text, **more)) as flow:
        done = flow.run(180)
    if done["Send"]["status"] != "Succeeded":
        raise RuntimeError(f"not sent: {done['Send']['error']} {str(done['Send']['outputs'])[:300]}")
    return datetime.now().astimezone().strftime("%H:%M:%S")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sender", choices=SENDERS)
    parser.add_argument("kind", choices=("new", "reply"))
    parser.add_argument("--subject", required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--to", default="", help="needed when the team writes a new email; short names work: emma;lead")
    parser.add_argument("--cc", default="")
    parser.add_argument("--new-subject", default="")
    parser.add_argument("--attachment", default="", metavar="NAME", help="add a small made-up file with this name")
    args = parser.parse_args()
    dv = Dataverse()
    print("sent", send(dv, args.sender, args.kind, args.subject, args.text, to=resolve(args.to, dv.settings), cc=resolve(args.cc, dv.settings), new_subject=args.new_subject, attachment=args.attachment), args.sender, args.kind, repr(args.new_subject or args.subject))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
