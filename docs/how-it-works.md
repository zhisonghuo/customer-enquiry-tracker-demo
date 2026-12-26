# How it works

```mermaid
flowchart LR
  I[Shared mailbox: Inbox] --> F1[Email received]
  S[Shared mailbox: Sent Items] --> F2[Email sent]
  F1 --> L[(Email log)]
  F2 --> L
  L --> F3[Process email log<br>one email at a time]
  F3 <--> A[AI prompt:<br>reads the email]
  F3 --> E[(Enquiries)]
  F3 -. unclear .-> P[A person decides]
  P --> L
  D[Daily check, weekdays] --> T[Teams channel]
  D -- adds missed emails --> L
  F3 -- alert if it fails --> T
```

**The AI only reads. Fixed rules decide.** The prompt returns the type of email, the details it found and whether it is sure. What happens next is written in [`rules/rules.json`](../rules/rules.json), so the same answer always leads to the same change.

## One email, step by step

1. A capture flow saves the email as one row in the Email log. The list refuses a second row with the same message ID.
2. The processing flow takes the waiting rows one by one, oldest first.
3. Automatic replies are ignored by their subject, without using AI.
4. The prompt reads the newest message and answers in a fixed JSON form.
5. The flow looks for the enquiry, and the first step that finds something decides:

   | Step | Looks for |
   |---|---|
   | Thread | an enquiry that already has an email from the same conversation |
   | Reference | an ENQ number in the subject or text; the customer's address must match too |
   | Address | enquiries from the same address |

   Closed enquiries don't count. If the conversation belongs to a closed enquiry but the customer has an open one, a person chooses.

6. The rules say what to do: create an enquiry, fill in details, move the stage, or ask a person.

## Why there are no duplicates

- The log accepts each message ID only once.
- An enquiry remembers the email that created it, and that value must be unique as well.
- An enquiry also remembers every email already applied to it. This is saved in the same update as the change, so an email that comes a second time changes nothing.

## Why a person's work is safe

- On its own, the flow only fills empty details and moves a stage forward. This also holds for details in an email that says yes. A different value waits for a person.
- SharePoint refuses an update if the record has changed since the flow read it. The email then gets a new attempt, which starts from the person's version.

## When something fails

Each email gets three attempts. Then the row is marked Failed and the Teams channel gets one message with a link. Setting the row back to New starts again.

## What is in this repository

| Folder | Content |
|---|---|
| `flows/`, `prompts/`, `rules/` | The flows, the prompt and the rules as text. `tools/make_flows.py` writes the flow files. |
| `setup/` | Scripts that create the mailboxes, the site, the lists and the solution parts |
| `tools/`, `tests/` | Deployment, test emails, comparison with expected results, safety check before a push |
| `test-set/`, `proof/` | Made-up emails with expected results, and what really happened |
