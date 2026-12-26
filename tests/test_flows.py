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
