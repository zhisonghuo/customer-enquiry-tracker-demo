# Customer Enquiry Tracker

**A working demo with made-up data.** Customer emails in a shared Outlook mailbox become one Microsoft Lists record per enquiry. The record moves from New to Proposal sent to Confirmed as the emails go back and forth. When an email isn't clear, a person decides.

Built with Power Automate, one AI Builder prompt, SharePoint lists and Teams. The company, Tavenbrook Catering, and all its customers are invented.

## What it does

| Email | What happens in the list |
|---|---|
| A customer asks about an event | A new enquiry with date, guests, location, budget and special requests; missing details are named |
| The team sends a proposal | The same enquiry moves to **Proposal sent** |
| The customer says yes | The same enquiry moves to **Confirmed** |
| "Yes, but for 80 people" | It waits for a person, who applies it with one choice |
| An email in Spanish | An enquiry in English, with the language noted |
| A newsletter or an automatic reply | Logged, no enquiry |

On weekdays, a check in the morning adds emails that were missed and posts one Teams message if a customer has been waiting too long.

The AI only reads. Fixed rules decide what changes, and the same email never counts twice. [How it works](docs/how-it-works.md) explains why.

## Read more

- [How it works](docs/how-it-works.md)
- [Team guide](docs/team-guide.md): daily use and unclear emails
- [Test results](proof/results.md)
- [Licences and running costs](docs/licences-and-costs.md)
- [Possible next steps](docs/next-phase.md)

## Known limits

- Encrypted emails, or emails over the connector's size limit, may not be seen.
- If a customer has several open enquiries, a proposal sent as a new email needs the reference in its subject. Otherwise a person decides.
- Enquiries stay open until somebody closes them. Old open ones lead to more emails that need checking.
- Emails are processed one at a time, about two a minute. That suits a small team, not hundreds of emails an hour.
- Attachments are noted but not read.
- The mailbox must keep a copy of what is sent from it. An administrator sets this once.
- New event types can be added in the list. Renaming a stage needs a change in the flow.
- The test emails are short and made up. Real emails can be harder, so test the prompt with your own before you rely on it.

## Set it up

You need a Dataverse environment with AI Builder, a flow owner with Power Automate Premium, and rights to create a mailbox, a team and lists.

1. Copy [`settings.example`](settings.example) to the private place named in its first line, and fill it in there.
2. `setup/m365_setup.ps1` creates the mailboxes, `setup/site_setup.ps1` the team, lists and views.
3. `setup/solution_setup.py` creates the solution parts. Create the prompt from [`prompts/read-email.md`](prompts/read-email.md).
4. `python tools/deploy_flow.py <name>` deploys each flow in `flows/`.

`solution/` holds the exported solution as an alternative to steps 3 and 4.

Tests: `pip install -r requirements-dev.txt`, then `pytest -q`. The tests of the safety check also need [gitleaks](https://github.com/gitleaks/gitleaks).
