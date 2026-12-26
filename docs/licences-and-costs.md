# Licences and running costs

Checked on Microsoft Learn on 26 December 2026. Prices are US list prices from those pages; a contract can differ.

## Licences

| Part | What it needs | Source |
|---|---|---|
| The flow that reads emails with AI (`Enquiry - Process email log`) | **Power Automate Premium** for the flow's owner, or a Process license for the flow. Any flow with an AI Builder action is a premium flow. | [AI Builder licensing](https://learn.microsoft.com/ai-builder/administer-licensing#ai-builder-capability-rate-table), [Power Automate licensing FAQ](https://learn.microsoft.com/power-platform/admin/power-automate-licensing/faqs) |
| The other three flows | They use only Outlook, SharePoint, Teams and Content Conversion. Microsoft 365 licences include flows with standard connectors. | [Seeded licences](https://learn.microsoft.com/power-platform/admin/power-automate-licensing/deep-dive-on-specific-license#power-automate-seeded-licenses), [standard connectors](https://learn.microsoft.com/connectors/connector-reference/connector-reference-standard-connectors) |
| The shared mailbox | No licence up to 50 GB. Each person who uses it needs their own licensed mailbox. | [About shared mailboxes](https://learn.microsoft.com/microsoft-365/admin/email/about-shared-mailboxes) |
| The team that uses the lists | Microsoft 365 with SharePoint and Teams. They don't run the flow themselves: it starts from the list and runs as its owner. | [Power Automate licensing FAQ](https://learn.microsoft.com/power-platform/admin/power-automate-licensing/faqs) |

**Not confirmed:** whether a team that shares one owner's licence counts as "multiplexing" in a particular contract. Microsoft's FAQ describes the rule and recommends a Process license when many people share a premium flow. Ask the licence partner before going live.

## AI cost

Prompts are paid in Copilot Credits; one credit costs US$0.01 with pay-as-you-go. The credits once included in premium licences are ending: since 1 November 2026 new premium licences no longer bring any ([end of AI Builder credits](https://learn.microsoft.com/ai-builder/endofaibcredits)).

| Model in the prompt | Tier | Credits per 1,000 tokens | One sample email, as shown in the portal | 1,000 such emails |
|---|---|---|---|---|
| **GPT-6 Luna, used here** | Basic | 0.1 | 0.3 credits | about US$3 |
| GPT Chat Latest | Standard | 1.5 | 6 credits | about US$60 |

Both models read the made-up test emails correctly, so the demo uses the cheaper one ([results](../proof/prompt-check-2026-12-26.md)). Longer emails cost more. Automatic replies are ignored before the AI is used, and an email that a person decides about isn't read again.

## The cost that is easy to miss

In a pay-as-you-go environment, a premium flow whose owner has **no** Power Automate Premium licence costs **US$0.60 for each run** ([meters](https://learn.microsoft.com/power-platform/admin/pay-as-you-go-meters)). That is about 200 times the AI cost of one email here. With a licensed owner these runs aren't charged. Process licenses are ignored in a pay-as-you-go environment.

So: give the flow's owner a Premium licence first, then look at AI credits.
