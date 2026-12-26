import json

from tools.lists import patient_session
from tools.run_cases import CASES, SENDERS, burst_differences, compare, send_steps

ENQUIRY = {"case": "T1", "stage": "New", "guests": "60", "budget": {"has": "1,500"}}
ROW = {"case": "T1", "status": "Done"}
EXPECTED = {"enquiries": {"In Summer lunch": ENQUIRY}, "log": {"In Summer lunch": ROW}}


def actual(**changes):
    return {"enquiries": {"In Summer lunch": {"stage": "New", "guests": "60", "budget": "about 1,500 euros", **changes}}, "log": {"In Summer lunch": {"status": "Done"}}}


def test_everything_right_gives_no_differences():
    assert compare(EXPECTED, actual()) == []


def test_extra_enquiry_is_reported():
    found = actual()
    found["enquiries"]["In Something else"] = {"stage": "New"}
    (line,) = compare(EXPECTED, found)
    assert "In Something else" in line and "not expected" in line


def test_wrong_stage_is_reported():
    (line,) = compare(EXPECTED, actual(stage="Confirmed"))
    assert line.startswith("T1") and "Confirmed" in line and "New" in line


def test_missing_row_is_reported():
    found = actual()
    found["log"] = {}
    (line,) = compare(EXPECTED, found)
    assert "missing" in line and "In Summer lunch" in line


def test_cases_are_complete():
    data = json.loads(CASES.read_text(encoding="utf-8"))
    named = {r["case"] for part in ("before", "after") for kind in data["expected"][part].values() for r in kind.values()}
    listed = set(data["cases"])
    assert listed == {f"T{i}" for i in range(1, 22)}
    covered = " ".join(named)
    for case in ("T1", "T2", "T3", "T5", "T6", "T7", "T8", "T9", "T10", "T11", "T13", "T14", "T15", "T18", "T19", "T20"):
        assert case in covered.replace(",", " ").split(), case
    for wave in data["waves"]:
        for email in wave["emails"]:
            assert email["from"] in SENDERS
            assert "@" not in email["text"].replace("@harbourbooks.example", "")


def burst_log(**first):
    rows = [{"Title": f"Burst {n}", "CEMessageId": str(n), "CEStatus": "Done" if n < 3 else "Needs checking", "CEAttempts": 1.0} for n in range(20)]
    rows[0] |= first
    return rows


def test_burst_with_one_enquiry_for_each_customer_is_right():
    assert burst_differences(burst_log(), [{"CEEmail": c} for c in "abc"], 3, 20) == []


def test_burst_reports_a_duplicate_enquiry_a_second_attempt_and_a_lost_email():
    assert burst_differences(burst_log(), [{"CEEmail": c} for c in "abcc"], 3, 20)
    assert burst_differences(burst_log(CEAttempts=2.0), [{"CEEmail": c} for c in "abc"], 3, 20)
    assert burst_differences(burst_log()[:19], [{"CEEmail": c} for c in "abc"], 3, 20)


def test_only_reading_is_repeated():
    retry = patient_session().get_adapter("https://example.com").max_retries
    assert retry.total == 5 and retry.allowed_methods == ("GET",)


def test_each_sender_sends_one_email_after_the_other():
    settings = {key: f"{short}@x.example" for short, key in SENDERS.items()}
    emails = [{"from": sender, "kind": "new", "subject": "S", "text": "T"} for sender in ("emma", "lucia", "emma")]
    steps = send_steps(settings, emails, {})
    assert [step["runAfter"] for step in steps.values()] == [{}, {}, {"Send_0": ["Succeeded"]}]
