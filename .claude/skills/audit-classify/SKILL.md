---
name: audit-classify
description: "Classify who holds your slot in AI answers: for every question where you are not linked, tag the winning source as a rival page, a best-X list, a how-to guide, or a review/community site, and give the play for each type. Triggers on: 'who is beating me in ChatGPT', 'classify the winners', 'who holds my slot', 'what kind of pages win', 'winner type', '/audit-classify'. Step 3 of /ai-visibility-audit. Fills winner_type in citation-map.csv and writes classify.md."
metadata:
  version: 1.0.0
  stage: CAPTURE
  autonomy: L1
---

# Who holds your slot

When you lose a question, a specific page won it. The type of that page decides
the fix. A rival's comparison page and a Reddit thread need opposite plays.

Autonomy: L1. It tags and recommends. The user picks what to act on.

## Input

`citation-map.csv` in the audit folder (or `audit/example/gong/` to practise),
plus `profile.md` for rival names and domains.

## Step 1: tag each lost row

For every row of the latest run where `linked` is `no` and `linked_instead` is
not empty, set `winner_type` to one of:

| winner_type | What it looks like | Examples |
|---|---|---|
| `rival` | A competitor's own site: product, comparison, pricing or blog page | avoma.com on "Gong vs Clari" |
| `best-x-list` | A "best / top N [category]" roundup by a third party | zapier.com, techrepublic.com, a SaaS directory list |
| `how-to` | A guide that answers a job or problem, not a product list | blog.hubspot.com "how to coach reps" |
| `review-community` | Review sites, forums, Q&A, social | g2.com, capterra.com, trustpilot.com, reddit.com |
| `other` | Media, docs or help centers of a platform, unknown | learn.microsoft.com, a news story |

How to decide:
- Domain of a rival in the profile, or a company selling in the same category: `rival`.
  Many winners are rivals the user did not list. Name them in `notes`.
- If you can see the URL path or title, use it: `/best-`, `/top-`, "alternatives"
  on a third-party site is a `best-x-list`; `/how-to`, "guide" is `how-to`.
- If only the domain is known and it is not obvious, fetch the domain's page
  for that question (WebSearch the question plus the domain) or mark `other`
  and say "not checked" in `notes`. Never guess a type to fill the column.

Write the tags back into `citation-map.csv`. Do not change any other column.

## Step 2: the play for each type

| Type | Play | Checklist link |
|---|---|---|
| `rival` | Publish your own page for that exact question: "[you] vs [rival]", "[rival] alternatives", a pricing page with a number. Then beat their page on C1 to C8 | B2, B3, B5, C1 to C8 |
| `best-x-list` | Email the author with one proof point and ask to be added. Then publish your own criteria-led "how to choose a [category]" guide | E2, B1 |
| `how-to` | Write the better answer to that job: answer in the first 60 words, steps, a table, sourced numbers. Or ask the author to add your method as a step | B4, C1 to C8 |
| `review-community` | Update G2, Capterra and Trustpilot. Answer the cited threads as yourself, say who you are, help first | D4, E3 |
| `other` | Check whether the page describes you correctly. Fix the source if it does not | D1, D2 |

## Output: classify.md

1. A count table: winner type by question group (problem, category, comparison,
   use case, brand). Counts are questions, not rows; a question lost on two
   engines to two types counts once under each.
2. The top 10 domains holding your slot, with type and the questions they win.
3. The play for each type that appears, with the questions it covers.
4. One line on the biggest pattern, stated as a count ("Rival pages hold 9 of
   the 22 non-brand questions"), sourced to the map.

Suggest `/audit-gap` on the most frequent winning page, then `/audit-cluster`.
