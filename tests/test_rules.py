"""The decision table: what each kind of email does to an enquiry. The expected table is written out here by hand,
from the design, so a slip in rules.json can't hide."""
import json
from itertools import product
from pathlib import Path

RULES = json.loads((Path(__file__).resolve().parents[1] / "rules" / "rules.json").read_text(encoding="utf-8"))
AUTOMATIC = RULES["automatic"]
KINDS = ("staff", "unclear", "enquiry", "details", "confirmation", "confirmation_changes", "decline", "other", "us_proposal", "us_other")
MATCHES = ("one|New", "one|Proposal sent", "one|Confirmed", "several", "closed", "none")
ACTIONS = {"create", "fill", "propose", "confirm", "touch", "person", "ignore"}  # "close" only after a person's decision
DESIGN = {  # kind: one enquiry at New, at Proposal sent, at Confirmed, several, only closed, none
    "staff":                ("person", "person", "person", "person", "person", "person"),
    "unclear":              ("person", "person", "person", "person", "person", "person"),
    "enquiry":              ("person", "person", "person", "person", "create", "create"),
    "details":              ("fill", "fill", "fill", "person", "person", "person"),
    "confirmation":         ("person", "confirm", "touch", "person", "person", "person"),
    "confirmation_changes": ("person", "person", "person", "person", "person", "person"),
    "decline":              ("person", "person", "person", "person", "ignore", "ignore"),
    "other":                ("touch", "touch", "touch", "person", "person", "ignore"),
    "us_proposal":          ("propose", "propose", "person", "person", "person", "person"),
    "us_other":             ("touch", "touch", "touch", "ignore", "ignore", "ignore"),
}


def test_every_combination_has_a_rule():
    assert set(AUTOMATIC) == {f"{kind}|{match}" for kind, match in product(KINDS, MATCHES)}
    assert len(AUTOMATIC) == 60
    assert {rule["action"] for rule in AUTOMATIC.values()} <= ACTIONS


def test_table_matches_design():
    assert {key: rule["action"] for key, rule in AUTOMATIC.items()} == {
        f"{kind}|{match}": action for kind in KINDS for match, action in zip(MATCHES, DESIGN[kind])}


def test_every_person_rule_has_a_reason():
    for key, rule in AUTOMATIC.items():
        assert set(rule) == {"action", "reason"}, key
        assert bool(rule["reason"]) == (rule["action"] == "person"), key
        assert len(rule["reason"]) <= 255, key  # the Reason column is a single line of text


def test_only_clear_confirmation_at_proposal_sent_confirms():
    assert [key for key, rule in AUTOMATIC.items() if rule["action"] == "confirm"] == ["confirmation|one|Proposal sent"]


def test_create_only_when_no_open_enquiry_was_found():
    assert {key for key, rule in AUTOMATIC.items() if rule["action"] == "create"} == {"enquiry|none", "enquiry|closed"}


def test_a_persons_decision_covers_every_type():
    assert RULES["person"] == {"enquiry": "fill", "details": "fill", "proposal": "propose", "confirmation": "confirm", "decline": "close", "other": "touch"}
