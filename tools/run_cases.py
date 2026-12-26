"""Send the made-up emails in test-set/cases.json, wait until the flows are done, and compare both lists with what is expected.

  python tools/run_cases.py send            send all emails, wave by wave (the lists must be empty)
  python tools/run_cases.py check before    compare before a person has decided
  python tools/run_cases.py check after     compare after the decisions in the "Needs checking" view
  python tools/run_cases.py again           process every finished email again: no enquiry may change
  python tools/run_cases.py burst           close all enquiries, then send 20 emails at once

`check` also writes the result as JSON with --save FILE.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import TemporaryFlow  # noqa: E402
from tools.lists import Lists  # noqa: E402
from tools.send_test import MANUAL, SENDERS, resolve, steps  # noqa: E402

CASES = ROOT / "test-set" / "cases.json"
OPEN = ("New", "Processing")


# ---------------------------------------------------------------- comparing
def same(expected, actual) -> bool:
    if isinstance(expected, dict):
        return expected["has"].lower() in str(actual or "").lower()
    return expected == (actual if actual is not None else "")


def compare(expected: dict, actual: dict) -> list[str]:
    """One line for every difference; an empty list means everything is as expected."""
    lines = []
    for kind in ("enquiries", "log"):
        for key, wanted in expected[kind].items():
            found = actual[kind].get(key)
            if found is None:
                lines.append(f"{wanted['case']}: {kind}: '{key}' is missing")
                continue
            lines += [f"{wanted['case']}: {kind}: '{key}': {column} is {found.get(column)!r}, expected {value!r}"
                      for column, value in wanted.items() if column != "case" and not same(value, found.get(column))]
        lines += [f"-: {kind}: '{key}' is not expected" for key in actual[kind] if key not in expected[kind]]
    return lines


def expected_state(data: dict, part: str) -> dict:
    state = {kind: {key: dict(row) for key, row in data["expected"]["before"][kind].items()} for kind in ("enquiries", "log")}
    if part == "after":
        for kind, rows in data["expected"]["after"].items():
            for key, row in rows.items():
                state[kind][key] = {**state[kind].get(key, {}), **row}
    return state


# ---------------------------------------------------------------- reading the lists
def read_state(lists: Lists) -> tuple[dict, dict]:
    """The two lists in the words of cases.json, and the item ID of every enquiry."""
    log, enquiries = lists.rows("Email log"), lists.rows("Enquiries")
    names = {lists.settings[key].lower(): short for short, key in SENDERS.items()}
    keys, rows, count = {}, {}, {}
    for row in sorted(log, key=lambda r: (r["CEReceived"], r["Id"])):
        key = f"{row['CEDirection']} {re.sub(r'^ENQ-[0-9]+', '{ref}', row['Title'])}"
        count[key] = count.get(key, 0) + 1
        key += f" ({count[key]})" if count[key] > 1 else ""
        keys[row["CEMessageId"]] = key
        rows[key] = row
    by_id = {e["Id"]: keys.get(e["CESource"], f"? {e['Title']}") for e in enquiries}
    state = {"log": {key: {"status": r["CEStatus"], "type": r["CEType"] or "", "matched": r["CEMatchedBy"] or "", "enquiry": by_id.get(r["CEEnquiryId"], ""), "note": r["CENote"] or ""} for key, r in rows.items()},
             "enquiries": {by_id[e["Id"]]: {
                 "reference": e["Title"], "customer": e["CECustomer"], "email": names.get((e["CEEmail"] or "").lower(), e["CEEmail"]), "type": e["CEEventType"] or "",
                 "date": (datetime.fromisoformat(e["CEEventDate"].rstrip("Z")) + timedelta(hours=12)).strftime("%Y-%m-%d") if e["CEEventDate"] else "",
                 "guests": f"{e['CEGuests']:.0f}" if e["CEGuests"] is not None else "", "location": e["CELocation"] or "", "budget": e["CEBudget"] or "", "requests": e["CERequests"] or "",
                 "language": e["CELanguage"], "missing": e["CEMissing"] or "", "stage": e["CEStage"], "check": bool(e["CECheck"])} for e in enquiries}}
    return state, {key: item for item, key in by_id.items()}


def fixed_names(state: dict) -> dict:
    """References differ from run to run, so subjects that start with one are written as {ref}."""
    return {kind: {re.sub(r"\{ref:[^}]*\}", "{ref}", key): row for key, row in rows.items()} for kind, rows in state.items()}


def wait_until_done(lists: Lists, rows: int, seconds: int) -> None:
    end = time.time() + seconds
    while time.time() < end:
        log = lists.rows("Email log")
        if len(log) >= rows and not any(r["CEStatus"] in OPEN for r in log):
            return
        time.sleep(4)
    raise TimeoutError(f"after {seconds} s: {len(log)} of {rows} rows, open: {[r['Title'] for r in log if r['CEStatus'] in OPEN]}")


# ---------------------------------------------------------------- sending
def send_steps(settings: dict[str, str], emails: list[dict], references: dict[str, str]) -> dict:
    """The senders work side by side, each one email after the other: Outlook slows down a mailbox that sends many at once."""
    actions, last = {}, {}
    for number, email in enumerate(emails):
        subject = re.sub(r"\{ref:([^}]*)\}", lambda m: references[m[1]], email["subject"])
        part = steps(settings, email["from"], email["kind"], subject, email["text"], to=resolve(email.get("to", ""), settings), new_subject=email.get("new_subject", ""))
        text = json.dumps(part).replace("outputs('Find')", f"outputs('Find_{number}')").replace('"Find"', f'"Find_{number}"').replace('"Send"', f'"Send_{number}"')
        part = json.loads(text)
        if email["from"] in last:
            part[next(iter(part))]["runAfter"] = {last[email["from"]]: ["Succeeded"]}
        last[email["from"]] = f"Send_{number}"
        actions |= part
    return actions


def send_together(dv: Dataverse, emails: list[dict], references: dict[str, str]) -> None:
    """All emails of one wave leave within moments, from one temporary flow."""
    actions = send_steps(dv.settings, emails, references)
    with TemporaryFlow(dv, "TEMP - Send test emails", MANUAL, actions) as flow:
        done = flow.run(180)
    failed = {name: str(step["outputs"])[:200] for name, step in done.items() if step["status"] != "Succeeded"}
    if failed:
        raise RuntimeError(f"not sent: {failed}")


def send_all(data: dict, first_wave: int = 1) -> None:
    lists, dv = Lists(), Dataverse()
    rows = sum(len(wave["emails"]) for wave in data["waves"][:first_wave - 1])
    if first_wave > 1:
        wait_until_done(lists, rows, 300)
    elif lists.rows("Email log") or lists.rows("Enquiries"):
        raise SystemExit("the lists are not empty; run tools/reset_demo.py first")
    for number, wave in enumerate(data["waves"][first_wave - 1:], first_wave):
        start = time.time()
        state, ids = read_state(lists)
        for step in wave["first"]:
            lists.change("Enquiries", ids[step["enquiry"]], CEStage="Closed" if step["do"] == "close" else step["stage"])
        send_together(dv, wave["emails"], {key: row["reference"] for key, row in state["enquiries"].items()})
        rows += len(wave["emails"])
        wait_until_done(lists, rows, 300)
        print(f"wave {number}: {len(wave['emails'])} emails, done in {time.time() - start:.0f} s", flush=True)


# ---------------------------------------------------------------- two more checks
def content(enquiries: list[dict]) -> dict:
    """What a person would see in every enquiry, without the technical columns that change with every save."""
    return {e["Id"]: {k: v for k, v in e.items() if k == "Title" or k.startswith("CE")} for e in enquiries}


def again(lists: Lists) -> list[str]:
    """T4. A person has corrected a value first; every Done email is then set back to New."""
    first = min(lists.rows("Enquiries"), key=lambda e: e["Id"])
    lists.change("Enquiries", first["Id"], CEGuests=61)
    before, versions = content(lists.rows("Enquiries")), {e: lists.versions("Enquiries", e) for e in content(lists.rows("Enquiries"))}
    log = lists.rows("Email log")
    done = [r["Id"] for r in log if r["CEStatus"] == "Done"]
    for row in done:
        lists.change("Email log", row, CEStatus="New")
    wait_until_done(lists, len(log), 900)
    after = content(lists.rows("Enquiries"))
    now = {e: lists.versions("Enquiries", e) for e in after}
    lists.change("Enquiries", first["Id"], CEGuests=first["CEGuests"])
    lines = [f"enquiry {e}: {k} was {v!r}, is {after.get(e, {}).get(k)!r}" for e, row in before.items() for k, v in row.items() if after.get(e, {}).get(k) != v]
    lines += [f"enquiry {e}: was created" for e in after if e not in before]
    lines += [f"enquiry {e}: {versions[e]} versions, now {now.get(e)}" for e in before if now.get(e) != versions[e]]
    lines += [f"log row {r['Id']}: {r['CEStatus']}" for r in lists.rows("Email log") if r["Id"] in done and r["CEStatus"] != "Done"]
    print(f"{len(done)} emails processed again, {len(before)} enquiries compared")
    return lines


def burst_differences(log: list[dict], enquiries: list[dict], customers: int, emails: int) -> list[str]:
    """Each customer gets one enquiry. Their other emails arrive while it is open, so a person must decide about those."""
    count = {status: sum(r["CEStatus"] == status for r in log) for status in {r["CEStatus"] for r in log}}
    wanted = {"Done": customers, "Needs checking": emails - customers}
    lines = [] if count == wanted else [f"log: {count}, expected {wanted}"]
    lines += [] if len({r["CEMessageId"] for r in log}) == len(log) == emails else [f"log: {len(log)} rows, expected {emails} different emails"]
    lines += [f"{r['Title']}: attempt {r['CEAttempts']:.0f}" for r in log if r["CEAttempts"] != 1]
    lines += [] if len(enquiries) == customers == len({e["CEEmail"].lower() for e in enquiries}) else [f"{len(enquiries)} new enquiries, expected {customers}"]
    return lines


def burst(lists: Lists, emails: int = 20) -> list[str]:
    old_log, old = {r["Id"] for r in lists.rows("Email log")}, lists.rows("Enquiries")
    for enquiry in old:
        if enquiry["CEStage"] != "Closed":
            lists.change("Enquiries", enquiry["Id"], CEStage="Closed")
    customers = ("emma", "oakline", "lucia")
    start = time.time()
    send_together(Dataverse(), [{"from": customers[n % 3], "kind": "new", "subject": f"Burst {n + 1:02}", "text": f"Hello, could you cater a dinner for {30 + n} people on {n + 1} February 2028 at Mill House?"} for n in range(emails)], {})
    sent = time.time() - start
    wait_until_done(lists, len(old_log) + emails, 1500)
    log = [r for r in lists.rows("Email log") if r["Id"] not in old_log]
    times = sorted(datetime.fromisoformat(r["CEReceived"].rstrip("Z")) for r in log)
    print(f"{len(log)} emails received within {(times[-1] - times[0]).total_seconds():.0f} s, all processed {time.time() - start - sent:.0f} s after the last one was sent")
    return burst_differences(log, [e for e in lists.rows("Enquiries") if e["Id"] not in {o["Id"] for o in old}], len(customers), emails)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("send", "check", "again", "burst"))
    parser.add_argument("part", nargs="?", choices=("before", "after"), default="before")
    parser.add_argument("--from-wave", type=int, default=1, metavar="N", help="continue a run that was interrupted")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    data = json.loads(CASES.read_text(encoding="utf-8"))
    if args.what == "send":
        send_all(data, args.from_wave)
        return 0
    if args.what in ("again", "burst"):
        lines = again(Lists()) if args.what == "again" else burst(Lists())
        print("\n".join(lines) or "everything is as expected")
        return 1 if lines else 0
    actual, _ = read_state(Lists())
    lines = compare(fixed_names(expected_state(data, args.part)), actual)
    if args.save:
        args.save.write_text(json.dumps({"checked": args.part, "differences": lines, "actual": actual}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines) or "everything is as expected")
    print(f"{len(actual['enquiries'])} enquiries, {len(actual['log'])} log rows, {len(lines)} differences")
    return 1 if lines else 0


if __name__ == "__main__":
    raise SystemExit(main())
