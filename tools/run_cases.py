"""Send the made-up emails in test-set/cases.json, wait until the flows are done, and compare both lists with what is expected.

  python tools/run_cases.py send            send all emails, wave by wave (the lists must be empty)
  python tools/run_cases.py check before    compare before a person has decided
  python tools/run_cases.py check after     compare after the decisions in the "Needs checking" view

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
def send_together(dv: Dataverse, emails: list[dict], references: dict[str, str]) -> None:
    """All emails of one wave leave at the same moment, from one temporary flow."""
    actions = {}
    for number, email in enumerate(emails):
        subject = re.sub(r"\{ref:([^}]*)\}", lambda m: references[m[1]], email["subject"])
        part = steps(dv.settings, email["from"], email["kind"], subject, email["text"], to=resolve(email.get("to", ""), dv.settings), new_subject=email.get("new_subject", ""))
        text = json.dumps(part).replace("outputs('Find')", f"outputs('Find_{number}')").replace('"Find"', f'"Find_{number}"').replace('"Send"', f'"Send_{number}"')
        actions |= json.loads(text)
    with TemporaryFlow(dv, "TEMP - Send test emails", MANUAL, actions) as flow:
        done = flow.run(180)
    failed = {name: str(step["outputs"])[:200] for name, step in done.items() if step["status"] != "Succeeded"}
    if failed:
        raise RuntimeError(f"not sent: {failed}")


def send_all(data: dict) -> None:
    lists, dv, rows = Lists(), Dataverse(), 0
    if lists.rows("Email log") or lists.rows("Enquiries"):
        raise SystemExit("the lists are not empty; run tools/reset_demo.py first")
    for number, wave in enumerate(data["waves"], 1):
        start = time.time()
        state, ids = read_state(lists)
        for step in wave["first"]:
            lists.change("Enquiries", ids[step["enquiry"]], CEStage="Closed" if step["do"] == "close" else step["stage"])
        send_together(dv, wave["emails"], {key: row["reference"] for key, row in state["enquiries"].items()})
        rows += len(wave["emails"])
        wait_until_done(lists, rows, 300)
        print(f"wave {number}: {len(wave['emails'])} emails, done in {time.time() - start:.0f} s", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("send", "check"))
    parser.add_argument("part", nargs="?", choices=("before", "after"), default="before")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    data = json.loads(CASES.read_text(encoding="utf-8"))
    if args.what == "send":
        send_all(data)
        return 0
    actual, _ = read_state(Lists())
    lines = compare(fixed_names(expected_state(data, args.part)), actual)
    if args.save:
        args.save.write_text(json.dumps({"checked": args.part, "differences": lines, "actual": actual}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines) or "everything is as expected")
    print(f"{len(actual['enquiries'])} enquiries, {len(actual['log'])} log rows, {len(lines)} differences")
    return 1 if lines else 0


if __name__ == "__main__":
    raise SystemExit(main())
