"""Empty the demo: the rows in Enquiries and Email log, and the emails in the demo's own four mailboxes.

  python tools/reset_demo.py             only shows what would be deleted
  python tools/reset_demo.py --delete    deletes it

In the builder's own mailbox only test emails count: those with a subject that starts with "T151112", and those
sent to the enquiries mailbox. Emails go to Deleted Items, rows go to the site's recycle bin. Settings stay.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import TemporaryFlow, connector  # noqa: E402
from tools.lists import Lists  # noqa: E402
from tools.send_test import MANUAL, OUTLOOK  # noqa: E402

DEMO = ("MAILBOX", "CUSTOMER_EMMA", "CUSTOMER_OAKLINE", "CUSTOMER_LUCIA")
FOLDERS = ("Inbox", "SentItems")
OLD_TESTS = "T151112"


def ours(settings: dict[str, str], key: str, email: dict) -> bool:
    """Is this a test email that may go?"""
    if key in DEMO:
        return True
    return OLD_TESTS in (email.get("subject") or "") or settings["MAILBOX"].lower() in (email.get("toRecipients") or "").lower()


def find_emails(dv: Dataverse) -> list[tuple[str, str, dict]]:
    actions, places = {}, {}
    for key in (*DEMO, "OWNER_UPN"):
        for folder in FOLDERS:
            searches = [""] if key in DEMO else [f"subject:{OLD_TESTS}", f"to:{dv.settings['MAILBOX']}"]
            for number, search in enumerate(searches):
                name = f"{key}_{folder}_{number}"
                places[name] = (key, folder)
                actions[name] = connector(OUTLOOK, "GetEmailsV3", {"mailboxAddress": dv.settings[key], "folderPath": folder, "fetchOnlyUnread": False, "includeAttachments": False, "top": 500, **({"searchQuery": search} if search else {})})
    with TemporaryFlow(dv, "TEMP - List test emails", MANUAL, actions) as flow:
        done = flow.run(180)
    found = {}
    for name, (key, folder) in places.items():
        if done[name]["status"] != "Succeeded":
            raise RuntimeError(f"{name}: {done[name]['error']} {str(done[name]['outputs'])[-300:]}")
        for email in done[name]["outputs"]["body"]["value"]:
            if ours(dv.settings, key, email):
                found[email["id"]] = (key, folder, email)
    return list(found.values())


def delete_steps(settings: dict[str, str], emails: list[tuple[str, str, dict]]) -> dict:
    """One at a time in each mailbox: Outlook slows down a mailbox that gets many requests at once."""
    actions, last = {}, {}
    for number, (key, _, email) in enumerate(emails):
        after = {last[key]: ["Succeeded"]} if key in last else {}
        last[key] = f"Delete_{number}"
        actions[last[key]] = connector(OUTLOOK, "DeleteEmail_V2", {"messageId": email["id"], "mailboxAddress": settings[key]}, after)
    return actions


def delete_emails(dv: Dataverse, emails: list[tuple[str, str, dict]]) -> None:
    for start in range(0, len(emails), 40):
        with TemporaryFlow(dv, "TEMP - Delete test emails", MANUAL, delete_steps(dv.settings, emails[start:start + 40])) as flow:
            failed = [name for name, step in flow.run(240).items() if step["status"] != "Succeeded"]
        if failed:
            raise RuntimeError(f"{len(failed)} emails were not deleted")


def main() -> int:
    lists, dv = Lists(), Dataverse()
    rows = {name: lists.rows(name) for name in ("Email log", "Enquiries")}
    emails = find_emails(dv)
    for name, found in rows.items():
        print(f"\n{name}: {len(found)} rows")
        for row in found:
            print("   ", row["Title"], "|", row.get("CECustomer") or row.get("CEDirection"))
    for (key, folder), number in Counter((k, f) for k, f, _ in emails).items():
        print(f"\n{key} {folder}: {number} emails")
        for subject, times in Counter(e.get("subject") or "(no subject)" for k, f, e in emails if (k, f) == (key, folder)).items():
            print("   ", subject, f"(x{times})" if times > 1 else "")
    if "--delete" not in sys.argv:
        print("\nnothing deleted; add --delete to delete all of this")
        return 0
    for name, found in rows.items():
        for row in found:
            lists.remove(name, row["Id"])
    delete_emails(dv, emails)
    print("\ndeleted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
