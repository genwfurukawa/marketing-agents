---
name: audit-site-check
description: "Run the 25-point AI visibility checklist on your own site: can AI crawlers reach your pages, do you have a page for each buyer question, can AI quote the answer, does AI describe you correctly, and do you know who wins instead. Yes or no for each, with evidence and the fix. Triggers on: 'run the checklist', '25 checks', 'check my site for AI search', 'robots.txt AI crawlers', 'is my site citable', '/audit-site-check'. Step 6 of /ai-visibility-audit. Writes site-check.csv."
metadata:
  version: 1.0.0
  stage: CAPTURE
  autonomy: L1
---

# Site check: the 25 checks

The checklist is `audit/checklist.md`: 25 yes/no checks in five groups. Each takes
under two minutes. A "no" is a fix.

| Group | Asks |
|---|---|
| A. Can AI reach your pages? | robots.txt, CDN bot rules, content in HTML, Bing index, dead URLs AI still cites |
| B. Do you have a page for each question? | category guide, vs pages, alternatives, use cases, pricing with a number |
| C. Can AI quote the answer? | first 60 words, question headings, tables, sourced numbers, freshness, schema, author, self-contained sections |
| D. Does AI describe you correctly? | one description everywhere, direct "What is [you]?" answers, every owned domain counted, review profiles |
| E. Who wins instead? | winner type known, on the cited lists, in the cited threads |

Autonomy: L1. It checks and reports. It changes nothing.

## How to run each check

Read the row in `audit/checklist.md` and do what "How to check" says. You can do
most of them directly:

- **A1:** fetch `<site>/robots.txt`. Look for GPTBot, OAI-SearchBot, ChatGPT-User,
  PerplexityBot, ClaudeBot, Google-Extended and any blanket `Disallow: /`.
- **A3, C1 to C8:** fetch the page HTML and check the text is there without JavaScript.
  Run C on the page that should answer the top lost question, or the homepage if unsure.
- **A5:** for every owned URL in `citation-map.csv` `sources` (if full URLs were
  logged), check the status code.
- **B1 to B5:** fetch `<site>/sitemap.xml` (and child sitemaps) and search the URLs.
- **D3:** compare the profile's owned domains against owned-looking domains in the map.
- **E1:** yes if `winner_type` is filled for every lost row.

Some checks need the user: A2 (CDN settings), A4 (Bing Webmaster Tools), D1 (LinkedIn,
G2, Crunchbase text), D2 (ask the engines "What is [brand]?"), D4 (review profiles).
List those together and ask the user once. Mark any check you could not do as
`not checked`, never as yes.

## Output: site-check.csv

Columns: `check_id,group,check,result,evidence,fix` (template in `audit/templates/`).
`result` is `yes`, `no` or `not checked`. `evidence` quotes what you saw (a robots.txt
line, a URL, a heading). `fix` is the checklist's fix, made specific to this site.

Then show the user every `no`, grouped A to E, and suggest `/audit-fixes`.
