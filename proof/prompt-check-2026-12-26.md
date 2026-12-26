# Check of the prompt "CE Read email", 2026-12-26

20 made-up emails (`test-set/emails.json`), model GPT Chat Latest, temperature 1. All answers are in the two JSON files next to this one, as they came.

| Round | Runs | Right | What went wrong |
|---|---|---|---|
| 1 | 20 emails once | 19 of 20 | P06: "Our budget is 2,000" was left empty. The prompt asked for "the amount with its currency". The line now says that an amount without a currency counts too. |
| 2 | 20 emails twice | 39 of 40 | P15, second run: event type "Lunch" was reported as invented. The word is in the subject ("Your lunch: our proposal"), so the expected answer was wrong, not the prompt. |

After round 2 the expected answers of P06, P07, P15 and P16 were corrected: "Lunch" stands in their subject, so "Lunch" or empty is right, and nothing else. The saved answers of round 2, compared again: 40 of 40. No new run was made after this correction.

In all 60 answers: no false confirmation, no invented detail, and the same type for the same email in both runs of round 2.
