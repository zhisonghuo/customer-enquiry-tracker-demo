"""Rules every flow in flows/ must follow, and the tool that deploys them."""
import json
import re

import pytest

from tools import deploy_flow
from tools.dataverse import WrongEnvironment, confirm_environment

FILES = sorted(f.stem for f in deploy_flow.FOLDER.glob("*.json"))
CAPTURE = {"email-received": ("Inbox", "In"), "email-sent": ("SentItems", "Out")}
READ_ONLY = {"GetItems", "GetItem", "GetEmailsV3", "HtmlToText", "SharedMailboxOnNewEmailV2", "aibuilderpredict_customprompt", "PostMessageToConversation"}


def walk(actions):
    for name, action in actions.items():
        yield name, action
        for branch in (action, action.get("else", {}), action.get("default", {}), *action.get("cases", {}).values()):
            yield from walk(branch.get("actions", {}))


def operation(action):
    inputs = action.get("inputs")
    return inputs.get("host", {}).get("operationId", "") if isinstance(inputs, dict) else ""


def definition(name):
    return deploy_flow.load(name)["flow"]["properties"]["definition"]


class FakeDataverse:
    settings = {"MAILBOX": "box@example.com"}

    def __init__(self, found=()):
        self.found, self.calls = list(found), []

    def find(self, *_):
        return self.found

    def call(self, *args, **_):
        self.calls.append(args)
        return {"_entity": "workflows(new-id)"}


def test_the_expected_flows_are_there():
    assert set(CAPTURE) <= set(FILES)


@pytest.mark.parametrize("name", FILES)
def test_no_hardcoded_ids(name):
    text = (deploy_flow.FOLDER / f"{name}.json").read_text(encoding="utf-8")
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}", text, re.I)
    assert not re.search(r"onmicrosoft|sharepoint\.com|thread\.tacv2|@[a-z0-9-]+\.(com|net|org)", text, re.I)


@pytest.mark.parametrize("name", FILES)
def test_every_flow_has_a_failure_path(name):
    actions = definition(name)["actions"]
    on_failure = [a for a in actions.values() if any("Failed" in states and "TimedOut" in states for states in a.get("runAfter", {}).values())]
    inside = [a for step in on_failure for _, a in walk({"x": step})]
    assert any(operation(a) == "PostMessageToConversation" for a in inside), "no alert"
    assert any(a["type"] == "Terminate" and a["inputs"]["runStatus"] == "Failed" for a in inside), "a failed run would look green"


@pytest.mark.parametrize("name", FILES)
def test_no_flow_can_send_mail(name):
    for step, action in walk(definition(name)["actions"]):
        inputs = json.dumps(action.get("inputs", {}))
        if "shared_office365" in inputs:
            assert operation(action) in READ_ONLY, step


@pytest.mark.parametrize("name", CAPTURE)
def test_capture_flows_only_write_to_the_log(name):
    folder, direction = CAPTURE[name]
    flow = definition(name)
    trigger = next(iter(flow["triggers"].values()))
    assert operation(trigger) == "SharedMailboxOnNewEmailV2" and trigger["inputs"]["parameters"]["folderId"] == folder
    writes = [a for _, a in walk(flow["actions"]) if operation(a) and operation(a) not in READ_ONLY]
    assert [operation(a) for a in writes] == ["PostItem"]
    values = writes[0]["inputs"]["parameters"]
    assert values["table"] == "Email log" and values["item/CEDirection/Value"] == direction and values["item/CEStatus/Value"] == "New"
    assert "'(no subject)'" in values["item/Title"] and "20000" in values["item/CEText"] and "255" in values["item/CEMessageId"]


def test_the_two_capture_flows_differ_only_in_folder_and_direction():
    one, two = (json.dumps(definition(n)) for n in CAPTURE)
    assert one.replace('"Inbox"', '"SentItems"').replace('"In"', '"Out"') == two


def test_unfilled_placeholder_stops_deploy():
    dv = FakeDataverse()
    with pytest.raises(deploy_flow.Unfilled, match="NOT_THERE"):
        deploy_flow.fill('{"a": "{{NOT_THERE}}"}', dv)
    with pytest.raises(deploy_flow.Unfilled, match="prompt:Missing"):
        deploy_flow.fill('{"a": "{{prompt:Missing}}"}', dv)
    assert dv.calls == []


def test_placeholders_are_filled_and_rules_arrive_as_an_object():
    filled = json.loads(deploy_flow.fill('{"a": "{{MAILBOX}}", "b": "{{rules}}"}', FakeDataverse()))
    assert filled["a"] == "box@example.com"
    assert filled["b"]["person"]["confirmation"] == "confirm"


def test_wrong_environment_stops_deploy():
    settings = {"TENANT_ID": "a", "ENVIRONMENT_ID": "b"}
    with pytest.raises(WrongEnvironment):
        confirm_environment({"TenantId": "a", "EnvironmentId": "other"}, settings)
    confirm_environment({"TenantId": "A", "EnvironmentId": "b"}, settings)


# ---------------------------------------------------------------- the generator and the processing flow
def process_actions():
    return dict(walk(definition("process-email-log")["actions"]))


@pytest.mark.parametrize("name", FILES)
def test_flow_files_are_what_the_generator_writes(name):
    from tools import make_flows
    assert (deploy_flow.FOLDER / f"{name}.json").read_text(encoding="utf-8") == make_flows.text(name)


def test_one_run_at_a_time():
    trigger = next(iter(definition("process-email-log")["triggers"].values()))
    assert trigger["runtimeConfiguration"]["concurrency"]["runs"] == 1


def test_trigger_ignores_finished_rows():
    trigger = next(iter(definition("process-email-log")["triggers"].values()))
    (only,) = trigger["conditions"]
    assert "'New'" in only["expression"] and "'Needs checking'" in only["expression"] and "CEDecision" in only["expression"]
    assert not re.search("'(Done|Ignored|Failed|Processing)'", only["expression"])


def test_rules_in_flow_equal_rules_json():
    flow = json.loads(deploy_flow.fill(json.dumps(definition("process-email-log")).replace("{{prompt:CE Read email}}", "x"), FakeDataverse()))
    rules = dict(walk(flow["actions"]))["Rules"]["inputs"]
    assert rules == json.loads(deploy_flow.RULES.read_text(encoding="utf-8"))


def test_applied_id_is_saved_with_the_change():
    actions = process_actions()
    changes = [a for a in actions.values() if operation(a) == "HttpRequest" and "'Enquiries'" in a["inputs"]["parameters"]["parameters/uri"]
               and a["inputs"]["parameters"]["parameters/method"] == "POST"]
    bodies = [a["inputs"]["parameters"]["parameters/body"] for a in changes]
    others = [b for b in bodies if "Columns_to_save" not in b]
    assert len(bodies) - len(others) == 2  # create and update
    assert sorted(set(re.findall(r'"(CE\w+|Title)', " ".join(others)))) == ["CECheck", "CEReason", "Title"]  # the rest only sets the reference and the mark
    assert any("CEApplied" in c for c in actions["All_columns"]["inputs"])


def test_an_enquiry_changed_by_a_person_in_between_is_not_overwritten():
    headers = process_actions()["Update_enquiry"]["inputs"]["parameters"]["parameters/headers"]
    assert "odata.etag" in headers["IF-MATCH"]


def test_automatic_replies_never_reach_the_prompt():
    step = process_actions()["Automatic_reply"]
    assert "Read_email" in dict(walk(step["else"]["actions"])) and "Read_email" not in json.dumps(step["actions"])


def test_groups_are_not_nested_too_deep():
    def depth(actions, level=0):
        return max([level] + [depth(branch.get("actions", {}), level + 1) for a in actions.values()
                              for branch in (a, a.get("else", {}), a.get("default", {}), *a.get("cases", {}).values()) if branch.get("actions")])
    assert depth(process_actions() and definition("process-email-log")["actions"]) <= 8  # the limit in Power Automate


def test_details_in_an_email_of_type_other_are_not_lost():
    step = process_actions()["Kind_for_the_rule"]["inputs"]
    for field in ("eventType", "eventDate", "guests", "location", "budget", "specialRequests"):
        assert f"['{field}']" in step
    assert "'details'" in step and "['phone']" not in step
    assert "outputs('Kind_for_the_rule')" in json.dumps(process_actions()["Automatic_rule"]["inputs"])


def test_details_in_a_confirmation_are_saved_and_differences_wait():
    actions = process_actions()
    assert "'confirm'" in actions["Takes_details"]["inputs"] and "'confirmation'" in actions["Takes_details"]["inputs"]
    decide = actions["Decide"]["inputs"]
    assert "outputs('Takes_details')" in decide["action"] and "Different_details" in decide["action"]
    assert "outputs('Takes_details')" in json.dumps(actions["Detail_columns"]["inputs"])
    assert any("CEMissing" in c and "Takes_details" in c for c in actions["All_columns"]["inputs"])


def test_closed_conversation_with_another_open_enquiry_waits():
    actions = process_actions()
    assert "body('By_address')" in actions["Open_by_address"]["inputs"]["from"]
    rule = actions["Automatic_rule"]["inputs"]
    for text in rule.values():
        assert "body('Open_by_address')" in text and "'closed'" in text and "'us_other'" in text


# ---------------------------------------------------------------- a person decides
def test_decision_path_does_not_run_the_prompt():
    actions = process_actions()
    step = actions["Answer_is_saved_already"]
    assert "Read_email" in step["else"]["actions"] and not step["actions"]
    condition = json.dumps(step["expression"])
    assert "['CEDecision']" in condition and "['CEAnswer']" in condition
    assert "outputs('Row')?['CEAnswer']" in actions["Answer"]["inputs"]["content"]


def test_apply_without_enquiry_stays_waiting():
    actions = process_actions()
    rule = json.dumps(actions["Rule"]["inputs"])
    assert "empty(body('Chosen'))" in rule and "'ask'" in rule
    result = actions["Row_result"]["inputs"]
    assert "'ask'" in result["CEStatus"] and "'Needs checking'" in result["CEStatus"]
    assert "'ask'" in result["CEDecision"] and "null" in result["CEDecision"]  # the Decision is cleared, so it can be picked again


def test_the_loop_takes_decided_rows():
    uri = process_actions()["Next_row"]["inputs"]["parameters"]["parameters/uri"]
    assert "(CEStatus eq 'Needs checking' and CEDecision ne null)" in uri


def test_special_requests_are_added_not_replaced():
    details = {d["column"]: d for d in process_actions()["Details"]["inputs"]}
    assert "concat(" in details["CERequests"]["save"] and "?['CERequests']" in details["CERequests"]["save"]
    assert details["CEGuests"]["save"] == details["CEGuests"]["new"]


def test_marks_without_a_waiting_email_are_removed():
    actions = process_actions()
    assert "CECheck eq 1" in actions["Marked_enquiries"]["inputs"]["parameters"]["parameters/uri"]
    assert actions["Every_marked_enquiry"]["type"] == "Foreach"


# ---------------------------------------------------------------- the daily check
def daily():
    return definition("daily-check")


def test_daily_check_runs_weekdays_at_nine():
    (trigger,) = daily()["triggers"].values()
    assert trigger["recurrence"]["frequency"] == "Week"
    assert trigger["recurrence"]["schedule"] == {"weekDays": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"], "hours": ["9"], "minutes": [0]}
    assert trigger["recurrence"]["timeZone"] == "{{TIME_ZONE}}"  # from the private settings


def test_catch_up_covers_two_weeks_and_both_folders():
    actions = dict(walk(daily()["actions"]))
    reads = [a["inputs"]["parameters"] for a in actions.values() if operation(a) == "GetEmailsV3"]
    assert {r["folderPath"] for r in reads} == {"Inbox", "SentItems"}
    assert all("Look_back_to" in r["searchQuery"] for r in reads)
    assert "addDays(utcNow(), -14)" in actions["Look_back_to"]["inputs"]
    assert "First_log_row" in actions["Look_back_to"]["inputs"]  # never emails from before the start


def test_catch_up_writes_the_same_row_as_the_capture_flows():
    def rows(name):
        return [a["inputs"]["parameters"] for _, a in walk(definition(name)["actions"]) if operation(a) == "PostItem"]
    added = {r["item/CEDirection/Value"]: r for r in rows("daily-check")}
    assert set(added) == {"In", "Out"}
    for name, (_, direction) in CAPTURE.items():
        (normal,) = rows(name)
        assert set(added[direction]) == set(normal)
        for column, value in normal.items():
            assert re.sub(r"items\('\w+'\)\?\['(\w+)'\]", r"triggerOutputs()?['body/\1']", str(added[direction][column])).replace(f"Text_{direction}", "Email_as_text") == str(value), column


def test_nothing_to_report_means_no_message():
    actions = dict(walk(daily()["actions"]))
    assert "Send_the_reminder" in actions["Something_to_report"]["actions"] and not actions["Something_to_report"]["else"]["actions"]


def test_reminder_counts_from_the_last_customer_email():
    actions = dict(walk(daily()["actions"]))
    uri = actions["Open_enquiries"]["inputs"]["parameters"]["parameters/uri"]
    assert "CEStage eq 'New'" in uri and "CEStage eq 'Proposal sent'" in uri and "CELastFrom eq 'Customer'" in uri
    late = json.dumps(actions["Late_enquiries"]["inputs"])
    assert "['CELastEmail']" in late and "CEReceived" not in late
    assert "for our answer" in json.dumps(actions["Send_the_reminder"]["inputs"])


def test_working_days():
    """The same formula as in the flow, against a plain count."""
    from datetime import date, timedelta
    from tools import make_flows
    assert "864000000000" in make_flows.weekdays_until("x")

    def until(day):
        n = day.toordinal() - 1  # 1 January 0001 was a Monday
        return n // 7 * 5 + min(n % 7 + 1, 5)
    for start in range(14):
        for length in range(30):
            a = date(2026, 12, 14) + timedelta(start)
            b = a + timedelta(length)
            assert until(b) - until(a) == sum((a + timedelta(i)).weekday() < 5 for i in range(1, length + 1))
