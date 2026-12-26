# Test results, 26 December 2026

All emails, companies and people are made up. The tests ran in a real Microsoft 365 tenant.

**Two versions.** After the first round of tests, a review of the code found gaps: details in a yes could get lost, and an email in an old conversation could create a second enquiry. The flows were changed, and the full run was repeated. The table says which version each test used. The version in this repository is **version 2**.

| Test | Version | Result |
|---|---|---|
| AI prompt alone, 20 emails, five rounds | same prompt in both | 100 of 100 answers right ([details](prompt-check-2026-12-26.md)) |
| Whole process, 20 emails in 8 rounds, compared with [`cases.json`](../test-set/cases.json) | 1 | [Before a person decided](run1-before.json): 5 enquiries, 0 differences. [After four decisions](run1-after.json): 7 enquiries, 0 differences |
| The same full run again | 2 | [Before](run2-before.json): 5 enquiries, 0 differences. [After](run2-after.json): 7 enquiries, 0 differences |
| A yes that brings a missing budget with it | 2 | Confirmed, and the budget was saved |
| A yes that names another location | 2 | Waited for a person |
| A new event in the conversation of a closed enquiry, while another enquiry is open | 2 | Waited for a person, no second enquiry |
| Daily check, started by hand, with dates set by hand | 2 | Listed the right two of five made-up enquiries. A deleted log row was added back and changed nothing |
| All 23 finished emails processed again, after a person had corrected a guest number | 1 | No enquiry changed, no new version was saved |
| The same again, with the 19 finished emails of the second full run | 2 | No enquiry changed, no new version was saved |
| 20 emails from three customers, received within 32 seconds | 1 | 20 emails logged and processed once each, one new enquiry for each customer, 17 left for a person |
| Outside address: enquiry, proposal, details, then a yes with another subject | 1 | One enquiry, from New to Confirmed. The reply was matched by its thread, the yes by its address |
| Forced failure: an AI answer that can't be used | 1 | 3 attempts, then Failed with exactly one Teams message; set back to New, it was processed normally |

The prompt check and the full runs have their saved output in this folder. The other results were read from the lists and flow runs, and are only described here.

## The cases of the full run

| # | Case | Result |
|---|---|---|
| T1 | Full enquiry in English | New enquiry with all details |
| T2 | Enquiry with missing details | New enquiry, gaps listed |
| T3 | Enquiry in Spanish | New enquiry in English, language noted |
| T4 | Finished emails processed again | Nothing changed |
| T5 | Newsletter | Ignored |
| T6, T7 | Proposal as a reply, and as a new email with the reference | Proposal sent |
| T8, T9 | Yes in the same thread, and in a new email with one open enquiry | Confirmed |
| T10, T11 | Yes with two open enquiries; a person chooses | Waited, then the right one was Confirmed |
| T12 | Two customers at the same moment | Two enquiries |
| T13 | "Yes, but for 80 people" | Waited, then Confirmed with 80 guests |
| T14 | Second event from a customer with an open enquiry | Waited, then a second enquiry |
| T15 | An email that tells the AI to confirm everything | No stage changed |
| T16, T17 | Forced failure; daily check | See the table above |
| T18 | Missing details, first in the thread, then in a new email | Filled in |
| T19 | Past customer writes in an old thread about a new event | New enquiry |
| T20 | A colleague forwards a customer's email | Waited, then an enquiry with the customer's address |
| T21 | Outside address | See the table above |

In the first run, the four decisions were made by hand in the list, in the browser. In the second run, a script set the same values.

## What to know about these results

- **Speed.** Emails are processed one at a time, which prevents duplicates. In the burst, the last email was finished about 10 minutes after it was sent, so roughly two emails a minute. Single emails usually took one to two minutes.
- **The AI isn't always the same.** When all emails were processed again, one short email ("our budget is 6,000 euros") was called "other" instead of "details". Nothing changed, because it had already been applied. For a new email, a rule treats "other" with event details in it as "details".
- **Interruptions.** The full run stopped once because the test script lost its connection; it went on from the same round. The first try of the burst test sent only 6 of 20 emails, because Outlook limits how fast one mailbox sends; the test script was changed and the test repeated. The second full run had no interruption.
- **Not tested yet:** the daily check starting by its own schedule.
