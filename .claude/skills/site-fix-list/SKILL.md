---
name: site-fix-list
description: "Turn one client's latest technical measurements (crawl, AI-crawler access, index status, page speed, Search Console, rank and AI Overview reads) into one ranked list of site changes, in the order they should ship, each sized for a single task. Triggers on: 'build the fix list', 'what should we fix on the site', 'audit to fixes', 'rank the site fixes', 'site audit for [client]', and month one of every engagement. Read-only: it writes a list. It never edits the site."
metadata:
  version: 1.0.0
---

# Site Fix List

One ranked list of changes for one client site. Each row is one change a builder can ship in one
pull request, with the evidence that triggered it and the number it should move.

Read the client's `config/voice-guide.md` before writing any text a person will read (pages, notes,
pitches, profiles, copy). It wins over every other style note in this file.

## Inputs

Resolve the client first (active-client convention: `client_config_path` argument, then
`CLIENT_CONFIG`). Read `config.yaml` for `brand.url` and competitors.

Measurement files, read by name from the newest weekly measurement run for the client (pass
`--run <dir>`; a dated folder such as
`intelligence/measurements/<date>/` works well). Each one is optional. Record which were missing.

| File | Gives |
|---|---|
| `crawl.json` | status codes, redirect chains, canonicals, meta robots, inbound internal links |
| `crawler_access.json` | per AI user agent: HTTP status, robots.txt allow, content present without JS |
| `url_inspection.json` | Google coverage state per sitemap URL |
| `psi.json` | mobile performance score and the failing audits per page |
| `gsc_candidates.json` | pages at position 8 to 20, high impressions with low CTR, falling clicks |
| `ranks.json` | rank per keyword, AI Overview shown or not, domains it cited |
| `indexnow.json` | pages changed since the last run |

Also read the previous run's list (`intelligence/fix-lists/`, newest file) so shipped and
still-open items carry over instead of being found again.

If no crawl and no Search Console file exist, stop and report that the measurement run is
missing. Do not build a list from guesses.

## Find

Check every page in the crawl against these. Each finding names the URL and quotes the value.

| Check | Finding when | Checklist id |
|---|---|---|
| Broken | status 4xx or 5xx on an internally linked URL | crawl |
| Redirect chain | more than one hop, or an internal link that points at a redirect | crawl |
| Canonical | missing, pointing at another URL without a reason, or at a non-200 | crawl |
| Noindex | `noindex` on a page that is in the sitemap | indexing |
| Not indexed | coverage is 'Crawled, currently not indexed' or 'Discovered, currently not indexed' for 14+ days | indexing |
| Orphan | zero inbound internal links | internal-links |
| AI crawler blocked | any of GPTBot, OAI-SearchBot, ClaudeBot, PerplexityBot gets non-200 or is disallowed | crawler-access |
| JS-only content | main content missing from raw HTML | crawler-access |
| Low CTR | in `gsc_candidates.json` with reason high impressions / low CTR | titles |
| Striking distance | average position 8 to 20 with 100+ impressions in 28 days | titles, then refresh |
| Schema | page type expects Organization, Article, FAQPage, Product or VideoObject and has none | schema |
| Speed | mobile performance under 50, or LCP over 4 s | speed |
| AI Overview miss | an AI Overview shows for a tracked keyword and cites a competitor, not the client | refresh |

## Rank

Score each finding 0 to 2 on three axes and sort by the total, highest first. Ties go to the
page with more impressions.

- **Reach:** 2 = the page has 500+ impressions in 28 days, or a sitewide issue; 1 = 50 to 499; 0 = under 50.
- **Severity:** 2 = the page cannot be read or indexed (broken, noindex, blocked, JS-only); 1 = it is read but loses clicks or citations; 0 = cosmetic.
- **Effort (inverted):** 2 = one file or one template; 1 = a few pages; 0 = needs a product or design decision.

Group sitewide causes into one row (one robots.txt rule, one template) instead of one row per URL.

## Output

Write `intelligence/fix-lists/{YYYY-MM-DD}.md` in the client repo:

1. One line: how many fixes, how many carried over, which input files were missing.
2. A table, ranked: `#`, `Fix` (verb first, under 12 words), `Pages`, `Evidence` (the quoted
   value and its file), `Moves` (clicks, impressions, ai or none), `Checklist`, `Score`, `State`
   (new, carried, shipped). Shipped means the previous list had it and the evidence is gone now.
3. Below the table, one paragraph per top-10 fix: what to change, exactly, and how the builder
   checks it is done (the file and value that must change on the next run).

Month one of an engagement, also write a client-facing summary at
`production/drafts/{YYYY-MM-DD}-site-audit.md` using the engine draft frontmatter
(`templates/engine/draft.md`, `format: audit`): what is wrong in plain words, the top 10 in order,
and the expected effect of each. It goes through the gates like any draft.


## Hard rules

- Every row quotes a value read from a file in this run. No row from memory or from general SEO advice.
- No fix that changes pricing, claims, positioning or legal text. Route those to the risk gate as a note.
- Print a final plain-text line: FIXLIST: {client} {n} fixes ({new} new, {carried} carried)
