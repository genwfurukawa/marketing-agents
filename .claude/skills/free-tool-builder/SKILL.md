---
name: free-tool-builder
description: "Build a free tool on the client's own domain (calculator, checker, grader, template, generator) that answers a buyer's search with a working result, or a programmatic page set generated from one template and a data file. Picks the idea from real search demand, specs it, builds it as a self-contained page, and tests it. Triggers on: 'build a free tool', 'make a calculator', 'lead magnet tool', 'free tools for [client]', 'programmatic pages', 'build pages from this dataset'. Builds on a branch for review; never deploys."
metadata:
  version: 1.0.0
---

# Free Tool Builder

Two modes. **Tool:** one interactive page that does a job a buyer searches for. **Programmatic:**
many pages from one template and one data file, each with a real, distinct answer.

Read the client's `config/voice-guide.md` before writing any text a person will read (pages, notes,
pitches, profiles, copy). It wins over every other style note in this file.

## Pick the idea (both modes)

Use evidence, in this order:

1. Search Console queries and keyword research for the client containing calculator, checker,
   template, generator, cost, pricing, 'how much', grader, score, compare.
2. Competitor tools: what ranks or gets cited for those queries (`gap.json`, `ranks.json`, or a search).
3. The client's product: a tool should do a small, honest slice of what the product does, so the
   next step is the product.

Score each idea 0 to 2 on Demand (searches or citations exist), Fit (leads to the product),
Buildable (runs in the browser with public or client data, no new backend). Build only ideas at 5 or 6.
Write the pick and the two runners-up to `research/free-tools/{YYYY-MM-DD}-pick.md`.

## Spec (write before building)

`production/drafts/tools/{slug}/spec.md`:

- the query it targets and its volume or citation count;
- inputs (fields, units, defaults, valid ranges);
- the formula or logic, with the source of every constant (a constant with no source is not used);
- the result: what number or verdict the user sees, and the one sentence that explains it;
- the next step after the result (one link, matching the client's offer);
- what it never does: store inputs, call a paid API from the browser, ask for an email before the result.

## Build: tool mode

- One self-contained HTML page in the client's site style, all logic in plain JavaScript in the page.
  If the logic needs a server (fetching a URL, an API key), it goes behind the client's existing
  worker or function, and the spec says so; never put a key in the page.
- Answer-first copy above the tool (40 to 60 words on what it does), a short method section below
  it with the formula and sources, FAQ for the 3 related questions, and schema via schema-generator
  (`SoftwareApplication` or `WebApplication`, plus FAQPage).
- The result works without JavaScript failing silently: bad input shows a plain message.

## Build: programmatic mode

- A data file (`data/{set}.csv` or `.json`) with one row per page. Each row must hold at least 3
  fields that make its page different. A set where pages differ only by a swapped noun is refused.
- One template that renders a page per row, with the title, H1, first sentence and table filled
  from the row.
- An index page listing every page, and each page linking to 3 siblings.
- Start with at most 25 pages. Expand only after the first 25 show impressions in Search Console.

## Test

- Tool: at least 5 input cases written in the spec with their expected result, run in a headless
  browser, results recorded in `production/drafts/tools/{slug}/tests.md`. One failing case blocks.
- Programmatic: render every page; check no empty field, no duplicate title, no page under 150 words
  of row-specific content.
- Run voice-validator on the copy and aeo-checker on one page.

## Hand-off

Write the built files into the client's site worktree with the page added to the sitemap, and
report the file paths and the preview path. The engine draft frontmatter goes in the spec file
(`templates/engine/draft.md`, `format: build`). A person merges and deploys.

## Hard rules

- No claimed accuracy, benchmark or average that is not sourced in the spec.
- No email gate in front of the result. An optional 'send me this' after the result is fine.
- Print a final plain-text line: TOOL: {client} {slug} {mode} {pages} page(s) on branch {branch}
