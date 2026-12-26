import json
from pathlib import Path

from tools.check_prompt import FIELDS, compare, portal_differences

ROOT = Path(__file__).resolve().parents[1]
EMAIL = {"direction": "In", "subject": "Lunch", "text": "Could you cater a lunch for 60 people?\nEmma Clarke", "history": "Looks great, please go ahead.",
         "expected": {"accept": [{"type": "enquiry", "clear": True}], "asksForChanges": False, "language": "English",
                      "fields": {"customer": "Emma Clarke", "guests": "60", "eventType": "Lunch"}}}


def answer(**changes):
    fields = {name: {"value": "", "state": "missing"} for name in FIELDS}
    fields |= {"customer": {"value": "Emma Clarke", "state": "found"}, "guests": {"value": "60", "state": "found"}, "eventType": {"value": "Lunch", "state": "found"}}
    fields |= changes.pop("fields", {})
    return {"emailType": "enquiry", "clear": True, "evidence": "cater a lunch for 60 people", "asksForChanges": False, "language": "English", "fields": fields} | changes


def expecting(**changes):
    return EMAIL | {"expected": EMAIL["expected"] | changes}


def test_right_answer_has_no_differences():
    assert compare(EMAIL, answer()) == []


def test_invented_value_is_reported():
    wrong = compare(EMAIL, answer(fields={"budget": {"value": "2,000", "state": "found"}}))
    assert len(wrong) == 1 and "INVENTED budget" in wrong[0]


def test_wrong_value_and_lost_value_are_reported():
    assert "guests" in compare(EMAIL, answer(fields={"guests": {"value": "16", "state": "found"}}))[0]
    assert "guests" in compare(EMAIL, answer(fields={"guests": {"value": "", "state": "missing"}}))[0]


def test_missing_field_is_reported():
    broken = answer()
    del broken["fields"]["phone"]
    assert "phone" in compare(EMAIL, broken)[0]


def test_wrong_type_is_reported():
    assert "emailType" in compare(EMAIL, answer(emailType="confirmation"))[0]


def test_evidence_not_in_email_is_reported():
    assert "evidence" in compare(EMAIL, answer(evidence="please go ahead"))[0]  # only in the quoted history
    assert "evidence" in compare(EMAIL, answer(evidence=""))[0]
    assert compare(EMAIL, answer(evidence="Cater a lunch  for 60 people?\nEmma")) == []  # spaces, line ends and capitals don't matter


def test_either_of_two_allowed_types_passes():
    email = expecting(accept=[{"type": "other", "clear": None}, {"clear": False}])
    assert compare(email, answer(emailType="other")) == []
    assert compare(email, answer(emailType="confirmation", clear=False)) == []
    assert compare(email, answer(emailType="confirmation", clear=True)) != []


def test_unclear_field_must_be_empty_and_unclear():
    email = expecting(fields=EMAIL["expected"]["fields"] | {"eventDate": {"state": "unclear"}})
    assert compare(email, answer(fields={"eventDate": {"value": "", "state": "unclear"}})) == []
    assert compare(email, answer(fields={"eventDate": {"value": "2027-04-03", "state": "found"}})) != []
    assert compare(email, answer()) != []


def test_words_in_any_order_and_alternatives():
    email = expecting(fields=EMAIL["expected"]["fields"] | {"budget": ["2,400|2400", "euro|EUR"]})
    assert compare(email, answer(fields={"budget": {"value": "about 2400 EUR", "state": "found"}})) == []
    assert compare(email, answer(fields={"budget": {"value": "2,400", "state": "found"}})) != []


def test_a_value_only_in_the_subject_may_be_found_or_left_empty():
    fields = {k: v for k, v in EMAIL["expected"]["fields"].items() if k != "eventType"} | {"eventType": {"maybe": "Lunch"}}
    email = expecting(fields=fields)
    assert compare(email, answer()) == []
    assert compare(email, answer(fields={"eventType": {"value": "", "state": "missing"}})) == []
    assert "INVENTED eventType" in compare(email, answer(fields={"eventType": {"value": "Dinner", "state": "found"}}))[0]


def test_the_twenty_emails_are_complete():
    data = json.loads((ROOT / "test-set" / "emails.json").read_text(encoding="utf-8"))
    assert [e["id"] for e in data["emails"]] == [f"P{n:02}" for n in range(1, 21)]
    for email in data["emails"]:
        assert set(email["expected"]["fields"]) <= set(FIELDS), email["id"]
        event_type = email["expected"]["fields"].get("eventType")
        event_type = event_type["maybe"] if isinstance(event_type, dict) else event_type
        assert event_type is None or event_type in data["eventTypes"], email["id"]


def test_portal_text_and_inputs_must_match_the_file():
    file = "# X\n\n```text\nRead [subject].\nEnd\n```\n"
    good = {"prompt": [{"type": "literal", "text": "Read "}, {"type": "inputVariable", "id": "subject"}, {"type": "literal", "text": ".\n End "}]}
    assert portal_differences(file, good) == []
    assert portal_differences(file, {"prompt": good["prompt"][:2]}) != []
