from tools.reset_demo import DEMO, ours

SETTINGS = {"MAILBOX": "box@example.com"}


def test_the_builders_own_emails_are_safe():
    assert not ours(SETTINGS, "OWNER_UPN", {"subject": "Invoice", "toRecipients": "someone@example.org"})
    assert not ours(SETTINGS, "OWNER_UPN", {"subject": None})
    assert ours(SETTINGS, "OWNER_UPN", {"subject": "RE: T151112 Lunch"})
    assert ours(SETTINGS, "OWNER_UPN", {"subject": "FW: Book launch", "toRecipients": "Box@example.com"})


def test_only_the_four_demo_mailboxes_are_emptied():
    assert set(DEMO) == {"MAILBOX", "CUSTOMER_EMMA", "CUSTOMER_OAKLINE", "CUSTOMER_LUCIA"}
