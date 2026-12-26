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

On weekdays, a check in the morning adds emails that were missed in the last 14 days. It posts one Teams message if a customer has been waiting too long for an answer, or if emails wait for a person.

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
- After a break of more than 14 days, or with more than 500 emails in a folder in that time, older missed emails have to be forwarded to the mailbox by hand.
- Emails are processed one at a time, about two a minute. That suits a small team, not hundreds of emails an hour.
- Attachments are noted but not read.
- The mailbox must keep a copy of what is sent from it. An administrator sets this once.
- New event types can be added in the list. Renaming a stage needs a change in the flow.
- The test emails are short and made up. Real emails can be harder, so test the prompt with your own before you rely on it.

## Set it up

This is a demo, not an installer: expect some manual steps. You need a **test tenant** and an administrator account with rights to create mailboxes, a team and an app registration, a Dataverse environment with AI Builder, and Power Automate Premium for the owner of the flows.

**Tools (Windows):** Python 3.13, PowerShell 7 with the modules `ExchangeOnlineManagement` and `PnP.PowerShell` 2.12.0, and the Azure CLI.

1. Create the folder `%LOCALAPPDATA%\customer-enquiry-demo`. Copy [`settings.example`](settings.example) there as `.env` and fill in the parts for the tenant, the people and the mailbox.
2. Create a Python environment in the same folder, called `.venv`, and install `requirements-dev.txt` in it. The scripts look for it there.
3. Register an app in Microsoft Entra ID: public client flows allowed, delegated permissions `AllSites.FullControl` (SharePoint), `Group.ReadWrite.All` and `User.Read.All` (Microsoft Graph), with admin consent. Its client ID goes in `PNP_CLIENT_ID`. Delete the app when you are finished.
4. Sign in twice: `python tools/signin.py login` for the lists, and `az login` with `AZURE_CONFIG_DIR` set to the folder from your settings, for Dataverse.
5. Run `setup/m365_setup.ps1` (mailboxes), then `setup/site_setup.ps1` (team, lists and views).
6. In Power Automate, create the connections for SharePoint, Teams, Office 365 Outlook, Content Conversion and Dataverse. Their IDs go in the settings.
7. Create the publisher named in `setup/solution_setup.py` and run that script. Then create the prompt from [`prompts/read-email.md`](prompts/read-email.md) in the solution, with the name `CE Read email`.
8. `python tools/deploy_flow.py <name>` for each file in `flows/`.

Instead of steps 7 and 8 you can import the solution: zip the **contents** of `solution/`, import the file, and choose your connections and settings. Then set the time zone of the flow `Enquiry - Daily check`, which is UTC in the export. This import has not been tested in a second environment.

Tests: `pytest -q`. The tests of the safety check also need [gitleaks](https://github.com/gitleaks/gitleaks).
