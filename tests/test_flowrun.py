"""Tests for tools/flowrun.py."""
import json
import requests

from tools.flowrun import read_outputs


def reply(text):
    answer = requests.Response()
    answer.status_code, answer._content = 200, text.encode()
    return answer


def test_json_outputs_are_read():
    assert read_outputs(reply('{"body": {"code": 100}}')) == {"body": {"code": 100}}


def test_outputs_that_are_not_json_are_kept_as_text():
    assert read_outputs(reply("Bot hasn't been installed")) == {"text": "Bot hasn't been installed"}


def test_connections_of_steps_inside_groups_and_conditions_are_found():
    from tools.flowrun import connector, definition
    inner = {"Check": {"type": "If", "runAfter": {}, "actions": {}, "else": {"actions": {"Tell": connector("shared_teams", "X", {})}}}}
    text = definition({}, {"Group": {"type": "Scope", "runAfter": {}, "actions": {"Add": connector("shared_sharepointonline", "Y", {}), **inner}}})
    assert set(json.loads(text)["properties"]["connectionReferences"]) == {"shared_sharepointonline", "shared_teams"}
