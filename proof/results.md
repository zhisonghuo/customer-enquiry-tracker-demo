# Test results, 26 December 2026

All emails, companies and people are made up. The tests ran in a real Microsoft 365 tenant with the flows from this repository.

| Test | Result |
|---|---|
| AI prompt alone, 20 emails, five rounds | 100 of 100 answers right ([details](prompt-check-2026-12-26.md)) |
| Whole process, 20 emails in 8 rounds, compared with [`cases.json`](../test-set/cases.json) | [Before a person decided](run1-before.json): 5 enquiries, 20 emails, 0 differences. [After four decisions](run1-after.json): 7 enquiries, 0 differences |
| All 23 finished emails processed again, after a person had corrected a guest number | No enquiry changed, no new version was saved |
| 20 emails from three customers, received within 32 seconds | 20 emails logged and processed once each, one new enquiry for each customer, 17 left for a person |
| Outside address: enquiry, proposal, details, then a yes with another subject | One enquiry, from New to Confirmed. The reply was matched by its thread, the yes by its address |
| Forced failure: an AI answer that can't be used | 3 attempts, then Failed with exactly one Teams message; set back to New, it was processed normally |
| Daily check, started by hand, with dates set by hand | Only the right one of four enquiries was listed; with a higher limit in Settings, no message; a deleted log row was added back and changed nothing |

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

The four decisions were made by hand in the list, in the browser.

## What to know about these results

- **Speed.** Emails are processed one at a time, which prevents duplicates. In the burst, the last email was finished about 10 minutes after it was sent, so roughly two emails a minute. Single emails usually took one to two minutes.
- **The AI isn't always the same.** When all emails were processed again, one short email ("our budget is 6,000 euros") was called "other" instead of "details". Nothing changed, because it had already been applied. For a new email, a rule treats "other" with event details in it as "details".
- **Interruptions.** The full run stopped once because the test script lost its connection; it went on from the same round. The first try of the burst test sent only 6 of 20 emails, because Outlook limits how fast one mailbox sends; the test script was changed and the test repeated. The flows weren't changed during these tests.
- **Failure, daily check and prompt** were tested earlier the same day, with the same version of the flows.
- **Not tested yet:** the daily check starting by its own schedule.
