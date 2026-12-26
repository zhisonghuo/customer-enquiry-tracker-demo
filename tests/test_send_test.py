import pytest

from tools.send_test import check_recipients, resolve

SETTINGS = {"MAILBOX": "box@example.com", "CUSTOMER_EMMA": "emma@example.com", "TEAM_LEAD_UPN": "lead@example.com"}


def test_only_the_demos_own_addresses_can_get_a_test_email():
    check_recipients("box@example.com; Emma@example.com;", SETTINGS)
    for other in ("someone@example.org", "box@example.com; someone@example.org", ""):
        with pytest.raises(ValueError):
            check_recipients(other, SETTINGS)


def test_short_names_become_addresses_in_the_same_order():
    settings = {"TEAM_LEAD_UPN": "lead@demo.example", "CUSTOMER_LUCIA": "lucia@demo.example"}
    assert resolve("lead; lucia", settings) == "lead@demo.example;lucia@demo.example"
