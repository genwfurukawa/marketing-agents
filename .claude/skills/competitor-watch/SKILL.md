---
name: competitor-watch
description: "Weekly read of what a client's named competitors shipped (new and changed pages, pricing, launches, posts) and what it got them in Google and AI answers, written as one short note the client can read in Slack in two minutes, with what to do about it. Triggers on: 'competitor watch', 'what did competitors ship this week', 'weekly rival notes', 'what are [competitor] doing', and the weekly schedule. Read-only; writes one note and one state file."
metadata:
  version: 1.0.0
---

# Competitor Watch

Once a week, for each competitor in `config.yaml` `query_audit.competitors` (at most 6): what
changed, whether it is winning anything, and whether the client should respond.

Read the client's `config/voice-guide.md` before writing any text a person will read (pages, notes,
pitches, profiles, copy). It wins over every other style note in this file.

## Inputs

1. Competitor list and domains from the client config. A competitor without a domain is resolved
   once by search and written to the state file, never re-guessed.
2. State from last week: `intelligence/competitors/state.json` (per domain: sitemap URLs with
   lastmod, pricing page text hash, homepage H1 and title).
3. This week's measurement run when present: `ranks.json` (who ranks and who the AI Overview cites),
   `gap.json` (keywords they rank for and the client does not), and the tracking round's answers
   (which competitors are named, on which prompts).
4. Each competitor's sitemap, pricing page, homepage, changelog or blog index, read live.

## Detect

Per competitor, compare with the state file:

- **New pages:** sitemap URLs not seen before. Open each; record title, type (comparison,
  alternatives, tool, article, docs, landing) and the query it targets.
- **Changed pages:** lastmod moved on pricing, homepage, or a page that ranks for a tracked keyword.
  Quote the before and after where text changed (pricing numbers, headline, plan names).
- **Launches:** changelog or blog posts announcing product changes.
- **Wins:** movement in this week's data: a tracked keyword where they gained 3+ positions, an AI
  Overview that now cites them, prompts where AI answers now name them and did not last week.

First run for a client: record state only and write a baseline note listing what each competitor has
today (page counts by type, pricing summary). No change claims on a first run.

## Write

`intelligence/competitors/{YYYY-WXX}.md`, under 300 words:

1. One line: the single most important change this week and why it matters to the client.
2. Per competitor with a change: 1 to 3 bullets, each 'what they shipped, with the link' then 'what it got
   them' (a win from the data, or 'no measurable effect yet').
3. 'Respond': at most 3 actions for the client, each tied to a bullet above (a page to build or
   refresh, a placement to pursue, a claim to answer). Each action names the skill that would build it.
4. Competitors with no change: one line listing them.

Update `intelligence/competitors/state.json` with this week's values.

## Hard rules

- Every claim links to the competitor's own page or a measurement file. Nothing from memory.
- Report what changed and what the data shows. No guesses about a competitor's strategy or revenue.
- The note is client-visible: it goes through the voice gate and lands at Internal Review, not straight
  to the client channel.
- Print a final plain-text line: WATCH: {client} {changed}/{total} competitors changed, {actions} actions
