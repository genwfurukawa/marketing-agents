---
name: audit-fixes
description: "Turn the audit into a ranked fix list: every failed check and every page or outreach play, scored by questions affected x winnable x effort, with the top 5 for this month and a short summary of the audit. Triggers on: 'rank my fixes', 'top 5 fixes', 'what should I fix first', 'prioritise the audit', 'audit summary', '/audit-fixes'. Step 7 of /ai-visibility-audit. Writes fixes.csv and summary.md."
metadata:
  version: 1.0.0
  stage: CAPTURE
  autonomy: L1
---

# Rank the fixes

An audit that ends in forty findings ends in nothing. This step turns it into
five things to do this month, in order, with the reason for the order.

Autonomy: L1. Ranks and summarises. The user owns the list.

## Input

From the audit folder, whatever exists: `citation-map.csv`, `classify.md`,
`gaps.md`, `clusters.md`, `site-check.csv`. Say which are missing; rank what you have.

## Collect candidate fixes

- Every `no` in `site-check.csv`
- Every cluster's page or outreach play from `clusters.md`
- Every "Do this" in `gaps.md`

Merge duplicates (a missing vs page from B2 and a cluster for the same rival is one fix).

## Score each fix

| Factor | How | Values |
|---|---|---|
| Questions affected | Count of question ids the fix touches, from the map. Site-wide fixes (A1, A2, A3, D1) touch every question you are not linked on | a count |
| Winnable | How likely the fix changes who gets cited | 3 = high: your own page is missing or broken, or the winner is a list you can pitch. 2 = medium: you must beat a rival or how-to page on C1 to C8. 1 = low: the winner is a major review site, media or a community you cannot influence quickly |
| Effort | S = an hour, M = a day, L = a week or more | S = 1, M = 2, L = 3 |

`score = questions_affected x winnable / effort`. Sort by score, highest first.
A site-wide blocker (A1 or A2 failing) always ranks first: nothing else counts
while AI cannot read the site.

## Output 1: fixes.csv

Columns: `rank,check_id,fix,questions_affected,question_ids,winnable,effort,score,owner,done_by,status`.
Leave `owner` and `done_by` for the user. `status` = `todo`.

## Output 2: summary.md

Under 200 words. Run date, engines measured and skipped, the three scorecard
numbers with their fractions, the biggest pattern from `classify.md`, and the
top 5 fixes. Every number must appear in `citation-map.csv` or `scorecard.md`.
No predictions ("will double citations"). No ranks.

Then tell the user: **do not share this summary until `/audit-checker` passes.**
