---
name: audit-cluster
description: "Group the questions you lose into clusters that one page could win, using the citation map's winners and question intent, so you write five pages instead of twenty-two. Triggers on: 'cluster my losses', 'which questions can one page win', 'group the gaps', 'page plan from the audit', '/audit-cluster'. Step 5 of /ai-visibility-audit. Writes clusters.md."
metadata:
  version: 1.0.0
  stage: CAPTURE
  autonomy: L1
---

# Cluster the losses

Twenty-two lost questions is not twenty-two pages. Questions with the same
intent, won by the same kind of page, can usually be won by one page of yours.

Autonomy: L1. Proposes clusters and pages. The user decides what gets built.

## Input

`citation-map.csv` with `winner_type` filled (run `/audit-classify` first) and
`questions.csv`. Use the latest run only.

## Method

1. Take every question not linked on any engine.
2. Group by intent first (what the buyer is trying to decide), then check the
   group against the evidence: questions in a cluster should share winner type,
   and ideally share winning domains. If two questions are won by completely
   different kinds of pages, split them.
3. Each cluster gets one page: the page type (comparison, alternatives, pricing,
   use case, how-to guide, category guide), a working title in the buyer's words,
   and the H2s, which are the other questions in the cluster.
4. Clusters won by `best-x-list` or `review-community` sources may need outreach,
   not a page. Say so.
5. Check `templates/aeo_page_types/` for a matching template and name it.

## Output: clusters.md

For each cluster, largest first:

```
## Cluster: <name>  (<n> questions)
Questions: <ids and text>
Winning now: <domains, with winner type and count of questions each>
One page: <page type> "<working title>"
H2s: <the questions, rewritten as headings>
Template: templates/aeo_page_types/<file>.md
Or instead: <outreach play, if the winners are lists or communities>
```

End with a line per cluster: questions covered and the page or play. Every count
comes from the map. Suggest `/audit-site-check`, then `/audit-fixes`.
