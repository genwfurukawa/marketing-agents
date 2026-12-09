---
name: audit-questions
description: "Write the 25 buyer questions for an AI visibility audit, in the buyer's words, grouped problem / category / comparison / use case / brand. Triggers on: 'write my audit questions', 'question set', '25 buyer questions', 'what would buyers ask ChatGPT', '/audit-questions'. Step 1 of /ai-visibility-audit. Writes audits/<brand>/questions.csv."
metadata:
  version: 1.0.0
  stage: CAPTURE
  autonomy: L2
---

# Audit questions

The audit is only as good as its questions. Write them the way a buyer types,
not the way the company markets. A question nobody asks measures nothing.

Autonomy: L2. Drafts the set. The user approves it before anything runs.

## Input

`audits/<brand>/profile.md`: website, one-line description, buyer, three rivals.
If it is missing, run `/ai-visibility-audit` first or ask for those four things.

## Write 25 questions in five groups

| Group | Count | Pattern |
|---|---|---|
| problem | 5 | The pain before they know a product exists. "how to [problem] without [cost]" |
| category | 8 | "best [category] for [buyer]", "top [category] tools for [size] teams" |
| comparison | 5 | "[rival] alternatives", "[rival A] vs [rival B]", "cheaper alternative to [rival]" |
| use case | 4 | A specific job, team size or integration |
| brand | 3 | "[us] pricing", "[us] reviews", "is [us] worth it" |

Rules:
- Only the 3 brand questions may name the user's brand. The other 22 are where
  you find out if AI recommends them unprompted.
- No years. No marketing words a buyer would not say ("solution", "platform",
  "next-generation").
- Lowercase is fine. Short is fine. Buyers type fragments.
- If the user has real buyer language (sales call notes, G2 reviews, support
  tickets, `brain/ICP.md`), use their phrases first.

## Output

Write `audits/<brand>/questions.csv` with columns `id,question,group`
(template: `audit/templates/questions.csv`). `group` is one of
`problem, category, comparison, use case, brand`.

Then show the user the 25 as a table and ask them to cut or rewrite any that a
real buyer would not type. Save their edits. Do not run anything until they say
the set is right.

## No Claude Code? Paste this into any chatbot

```
Write 25 questions a buyer would type into ChatGPT or Perplexity while looking for a product like ours. Write them the way a buyer talks, not the way we market.

Our website: [URL]
What we sell, in one line: [one line]
Who buys it (role, company size): [buyer]
Our three main rivals: [rival 1], [rival 2], [rival 3]

Groups, with this many questions each:
- Problem (5): the pain before they know a product exists. "how to [problem] without [cost]"
- Category (8): "best [category] for [buyer]", "top [category] tools for [size] teams"
- Comparison (5): "[rival] alternatives", "[rival A] vs [rival B]", "cheaper alternative to [rival]"
- Use case (4): a specific job, team size or integration
- Brand (3): "[us] pricing", "[us] reviews", "is [us] worth it"

Rules: only the 3 brand questions may name us. No years. No marketing words a buyer wouldn't say. Output a table with two columns: question, group.
```
