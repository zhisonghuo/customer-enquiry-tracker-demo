from tools.reset_demo import DEMO, delete_steps, ours

SETTINGS = {"MAILBOX": "box@example.com"}


def test_the_builders_own_emails_are_safe():
    assert not ours(SETTINGS, "OWNER_UPN", {"subject": "Invoice", "toRecipients": "someone@example.org"})
    assert not ours(SETTINGS, "OWNER_UPN", {"subject": None})
    assert ours(SETTINGS, "OWNER_UPN", {"subject": "RE: T151112 Lunch"})
    assert ours(SETTINGS, "OWNER_UPN", {"subject": "FW: Book launch", "toRecipients": "Box@example.com"})


def test_only_the_four_demo_mailboxes_are_emptied():
    assert set(DEMO) == {"MAILBOX", "CUSTOMER_EMMA", "CUSTOMER_OAKLINE", "CUSTOMER_LUCIA"}


def test_one_deletion_at_a_time_in_each_mailbox():
    settings = {"MAILBOX": "a@x.example", "OWNER_UPN": "b@x.example"}
    steps = delete_steps(settings, [("MAILBOX", "Inbox", {"id": "1"}), ("OWNER_UPN", "Inbox", {"id": "2"}), ("MAILBOX", "SentItems", {"id": "3"})])
    assert [step["runAfter"] for step in steps.values()] == [{}, {}, {"Delete_0": ["Succeeded"]}]
