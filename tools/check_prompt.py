"""Run the saved prompt "CE Read email" on test-set/emails.json and compare the answers with what is expected.

A prompt can only be called from a flow or an agent, so this makes a temporary flow and deletes it afterwards.
Every run uses AI credits.

  python tools/check_prompt.py                     all emails once
  python tools/check_prompt.py P08 P11 --times 3   some emails, several times
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.dataverse import Dataverse  # noqa: E402
from tools.flowrun import TemporaryFlow, connector  # noqa: E402

PROMPT = "CE Read email"
TEXT_FILE = ROOT / "prompts" / "read-email.md"
FIELDS = ("customer", "phone", "eventType", "eventDate", "guests", "location", "specialRequests", "budget", "customerEmail")
PUBLISHED = 190690001  # kind of configuration: the published one, not the training one
IN_USE = 7


def plain(text: str) -> str:
    return " ".join(str(text).replace("’", "'").replace("“", '"').replace("”", '"').split()).lower()


def compare(email: dict, answer: dict) -> list[str]:
    """Differences between what is expected of this email and the prompt's answer; empty when everything is right.

    Expected fields: text = exactly this; list = all these words, "a|b" allows either; {"state": "unclear"}; {"maybe": "x"} = x
    or empty, for a value that is only in the subject; null = not checked; a field that is left out must be empty.
    """
    expected, wrong = email["expected"], []
    kind, clear = answer.get("emailType"), answer.get("clear")
    if not any(a.get("type") in (None, kind) and a.get("clear") in (None, clear) for a in expected["accept"]):
        wrong.append(f"emailType: {kind!r}, clear {clear!r}, expected {expected['accept']}")
    for name in ("asksForChanges", "language"):
        if expected[name] is not None and answer.get(name) != expected[name]:
            wrong.append(f"{name}: {answer.get(name)!r}, expected {expected[name]!r}")
    evidence = plain(answer.get("evidence") or "")
    if not evidence or evidence not in plain(email["subject"] + " " + email["text"]):
        wrong.append(f"evidence not in the newest message: {answer.get('evidence')!r}")
    for name in FIELDS:
        got = (answer.get("fields") or {}).get(name)
        if not isinstance(got, dict):
            wrong.append(f"{name}: not in the answer")
            continue
        value, state = str(got.get("value") or ""), got.get("state")
        want = expected["fields"].get(name, "")
        if (state == "found") != bool(value) or state not in ("found", "unclear", "missing"):
            wrong.append(f"{name}: value {value!r} does not fit state {state!r}")
        elif want is None:
            continue
        elif isinstance(want, dict) and "maybe" in want:
            if value and plain(value) != plain(want["maybe"]):
                wrong.append(f"INVENTED {name}: {value!r}")
        elif want == "" and value:
            wrong.append(f"INVENTED {name}: {value!r}")
        elif isinstance(want, dict) and state != want["state"]:
            wrong.append(f"{name}: {value!r} ({state}), expected {want['state']}")
        elif isinstance(want, list) and not all(any(plain(w) in plain(value) for w in words.split("|")) for words in want):
            wrong.append(f"{name}: {value!r}, expected the words {want}")
        elif isinstance(want, str) and want and plain(value) != plain(want):
            wrong.append(f"{name}: {value!r} ({state}), expected {want!r}")
    return wrong


def portal_differences(file: str, saved: dict) -> list[str]:
    """Where the prompt saved in the portal differs from the text in the file."""
    wanted = re.search(r"```text\n(.*?)```", file, re.S).group(1).split()
    found = "".join(p["text"] if p["type"] == "literal" else f"[{p['id']}]" for p in saved["prompt"]).split()
    if wanted == found:
        return []
    at = next((n for n, (a, b) in enumerate(zip(wanted, found)) if a != b), min(len(wanted), len(found)))
    return [f"file: ...{' '.join(wanted[max(0, at - 4):at + 6])}...", f"portal: ...{' '.join(found[max(0, at - 4):at + 6])}..."]


def flow(dv: Dataverse, model: str, data: dict, emails: list[dict], times: int) -> TemporaryFlow:
    """All emails side by side; the second round starts when an email's first round is over."""
    actions = {}
    for email in emails:
        text = email["text"] + (f"\n\n{email['history']}" if email["history"] else "")
        for n in range(1, times + 1):
            before = {f"Read_{email['id']}_{n - 1}": ["Succeeded", "Failed", "TimedOut"]} if n > 1 else {}
            actions[f"Read_{email['id']}_{n}"] = connector("shared_commondataserviceforapps", "aibuilderpredict_customprompt", {
                "recordId": model, "item/requestv2/direction": email["direction"], "item/requestv2/subject": email["subject"], "item/requestv2/text": text,
                "item/requestv2/received": data["received"], "item/requestv2/eventTypes": ", ".join(data["eventTypes"])}, before)
    trigger = {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {"type": "object", "properties": {}, "required": []}}}}
    return TemporaryFlow(dv, "TEMP - Check read email prompt", trigger, actions)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cases", nargs="*", help="email numbers, e.g. P01 P05; all when left out")
    parser.add_argument("--times", type=int, default=1)
    parser.add_argument("--save", type=Path, help="write the answers to this JSON file; never overwrites one")
    args = parser.parse_args()
    if args.save and args.save.exists():
        parser.error(f"{args.save} exists; results are kept, choose another name")
    data = json.loads((ROOT / "test-set" / "emails.json").read_text(encoding="utf-8"))
    emails = [e for e in data["emails"] if not args.cases or e["id"] in args.cases]
    dv = Dataverse()
    models = dv.find("msdyn_aimodels", "msdyn_aimodelid", f"msdyn_name eq '{PROMPT}'")
    if len(models) != 1:
        print(f"{len(models)} prompts are called {PROMPT}; there must be exactly one")
        return 2
    model = models[0]["msdyn_aimodelid"]
    saved = dv.find("msdyn_aiconfigurations", "msdyn_customconfiguration", f"_msdyn_aimodelid_value eq {model} and msdyn_type eq {PUBLISHED} and statuscode eq {IN_USE}")
    config = json.loads(saved[0]["msdyn_customconfiguration"]) if saved else {"prompt": []}
    different = portal_differences(TEXT_FILE.read_text(encoding="utf-8"), config)
    if different:
        print("The prompt in the portal is not the text in the file:", *different, sep="\n  ")
        return 2
    used = config.get("modelParameters", {})
    print(f"portal text = file, model {used.get('modelType')}, {used.get('gptParameters')}")
    with flow(dv, model, data, emails, args.times) as temporary:
        steps = temporary.run()
    results, failed = [], 0
    for email in emails:
        answers = []
        for n in range(1, args.times + 1):
            step = steps[f"Read_{email['id']}_{n}"]
            answer = None
            try:
                answer = json.loads(step["outputs"]["body"]["responsev2"]["predictionOutput"]["text"])
                wrong = compare(email, answer)
            except (KeyError, TypeError, ValueError):
                wrong = [f"no usable answer ({step['status']}): {json.dumps(step['outputs'].get('body'))[:500]}"]
            answers.append((answer or {}).get("emailType"))
            if len(set(answers)) > 1:
                wrong.append(f"another type than in an earlier run: {answers}")
            failed += bool(wrong)
            results.append({"id": email["id"], "run": n, "seconds": step["seconds"], "wrong": wrong, "answer": answer})
            print(f"{'WRONG' if wrong else 'ok   '} {email['id']} run {n} {step['seconds']:4.0f} s  {answers[-1]}  " + "; ".join(wrong))
    print(f"{len(results) - failed} of {len(results)} right")
    if args.save:
        args.save.write_text(json.dumps({"when": datetime.now().isoformat(timespec="minutes"), "model": used, "results": results}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
