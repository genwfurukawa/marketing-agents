---
name: page-refresh
description: "Rewrite an existing page that ranks 8 to 20, gets impressions without clicks, has gone stale, or loses its AI answer to a competitor, so it wins the query it already half-wins. Produces a revised draft of the live page plus new title and meta, never a new URL. Triggers on: 'refresh this page', 'update [url]', 'this page is stuck on page two', 'fix the CTR on [url]', 'refresh the top candidates', and rows from site-fix-list marked refresh or titles. Replaces the pruned content-refresh-agent."
metadata:
  version: 1.0.0
---

# Page Refresh

Revise one live page so it answers the queries it already shows for, better than the page that
ranks or gets cited above it. Same URL, same intent. A refresh that changes what the page is
about is a new page; stop and say so.

Read the client's `config/voice-guide.md` before writing any text a person will read (pages, notes,
pitches, profiles, copy). It wins over every other style note in this file.

## Inputs

1. The client config, `config/voice-guide.md`, and the `lessons.md` Always-apply block.
2. The page: its source file in the client's site repo when reachable, otherwise the live HTML.
3. Its Search Console rows: `gsc_page_query_cur.json` and `gsc_page_query_prev.json` from the newest
   measurement run (page plus query: clicks, impressions, CTR, position). Without them, stop with a
   BLOCKED line naming the missing 28-day export.
4. What beats it: for the top 3 queries by impressions, the current top result and, when the
   tracking round or `ranks.json` has it, the page the AI answer cites. Read those pages.
5. The Brain: `brain/truth.md` and `brain/proof/` for every number, price and claim.

## Diagnose (write this down before editing)

For the page, one short block:

- **Queries it shows for:** top 5 by impressions, with position and CTR.
- **Why it loses:** pick from: title does not match the query; answer buried below the fold;
  facts out of date; thinner than the winner (name what the winner has that this page lacks);
  no answer block an AI can quote; wrong intent for the query.
- **The one change that matters most.** Everything else in the edit supports it.

## Edit

Change in this order and stop when the diagnosis is covered:

1. **Title and meta description.** Title holds the top query's words in the first 60 characters.
   Meta under 155 characters, says what the reader gets. Give 2 title options, mark the pick.
2. **Opening.** The first sentence answers the top query. No warm-up.
3. **Facts.** Every date, price, feature and number checked against the Brain and the source it
   came from. Stale ones are updated or cut. Add the as-of date where a fact can age.
4. **Gaps.** Add the sections the winner has and this page lacks, only where the client has real
   material (Brain, proof, the founder's own experience). Never pad to match length.
5. **Answer blocks.** Each H2 that is a buyer question opens with a 40 to 60 word direct answer.
6. **Internal links.** 2 to 4 links in from related client pages, and out to the next step.
7. **Schema.** Run the schema-generator skill for the page type when it has none.

Keep every sentence that already earns clicks or is quoted by an AI answer, unless it is wrong.

## Output

Write `production/drafts/{YYYY-MM-DD}-refresh-{slug}.md` with the engine draft frontmatter
(`templates/engine/draft.md`), `format: article`, `channel: blog` or `aeo-page`, plus:

```yaml
refresh_of: {live URL}
target_queries: [{top 3 queries}]
baseline: {clicks, impressions, ctr, position for the last 28 days}
```

Body: the diagnosis block, then the full revised page, then a change list (what moved, what was
cut, what was added, with the reason for each). Then run voice-validator and aeo-checker on it.
It ships through the gates like a new draft.

## Hard rules

- Never change the URL, the slug, or the H1 topic. A redirect is a site-fix-list item, not a refresh.
- No new claim without a Brain source. Mark a missing one `[NEEDS SOURCE]` and leave it out of the page.
- Do not refresh a page changed in the last 28 days; its read is not in yet. Say so and stop.
- Print a final plain-text line: REFRESH: {client} {url} -> {draft path}
