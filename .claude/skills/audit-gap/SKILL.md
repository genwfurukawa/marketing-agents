---
name: audit-gap
description: "Compare the page that wins an AI answer with your page for the same question, check by check (answer in the first 60 words, question headings, tables or steps, sourced numbers, freshness, schema, author, self-contained sections), and say what to change. Triggers on: 'why does their page win', 'gap analysis', 'compare their page to mine', 'what is my page missing', '/audit-gap'. Step 4 of /ai-visibility-audit. Writes gaps.md."
metadata:
  version: 1.0.0
  stage: CAPTURE
  autonomy: L1
---

# Gap: their page vs yours

AI lifts passages, not pages. The winning page usually has a passage that
answers the question cleanly and something that makes it safe to quote. This
skill finds which of those your page is missing.

For a deeper single-page scorecard, `/cited-page-teardown` goes further on one URL.

Autonomy: L1. It compares and recommends. It edits nothing.

## Input

- A question from `citation-map.csv` (default: the question lost on the most
  engines to a `rival` or `how-to` page; ask the user to confirm)
- The winning URL. If the map has only the domain, ask the user for the URL or
  find it with WebSearch on the question plus the domain, and say which you used
- The user's page for that question. If there is none, say so: that is the gap,
  and the fix is a new page (checklist B1 to B5)

## Fetch both pages

Fetch the HTML of both. If a page will not load or its text is not in the HTML,
that is a finding (checklist A3), not a reason to guess. Record the date you
fetched them.

## Score both on C1 to C8 (from `audit/checklist.md`)

| ID | Check | What counts as yes |
|---|---|---|
| C1 | Answer in the first 60 words | The first paragraph under the H1 answers the title's question |
| C2 | Headings are the buyer's questions | Most H2s read like something a buyer would type |
| C3 | A table, steps or an FAQ | At least one |
| C4 | Specific numbers with a named source | Count them; quote two |
| C5 | Visible "Updated" date in the last 90 days | Give the date |
| C6 | Schema | List the JSON-LD `@type` values found |
| C7 | Named author with a reason to trust them | Byline and bio |
| C8 | Each section makes sense alone | Read one H2 section in isolation |

Quote the evidence for every yes. A yes with no quote is a no.

## Output: gaps.md

Append a section per question:

```
## <question>  (lost to <domain> on <engines>)
Winner: <url> (fetched YYYY-MM-DD)
Yours:  <url or "no page">

| Check | Winner | Yours | Evidence |
...

The wedge: <the 1 to 3 checks they pass and you fail, most important first>
Their weakness: <checks they fail, which your page could win on>
Do this: <specific edits, e.g. "Add a 3-sentence answer under the H1 that names the price range">
```

Suggest `/audit-cluster` next, so one new page can win several questions at once.
