---
name: audit-run
description: "Run the audit's buyer questions in ChatGPT and Perplexity (and any other engine you choose) and log, for each answer, whether you are named, whether you are linked, the first source that is not you, and every source. Then compute the scorecard: named rate, linked rate, Source Control Rate. Triggers on: 'run the audit questions', 'log my citation map', 'ask ChatGPT and Perplexity my questions', 'score my AI visibility', '/audit-run'. Step 2 of /ai-visibility-audit. Writes citation-map.csv and scorecard.md."
metadata:
  version: 1.0.0
  stage: CAPTURE
  autonomy: L2
---

# Audit run: ask, log, score

For every question, on every engine, record four things:

| Field | Values | Why it matters |
|---|---|---|
| `named` | yes / no / n/a | AI recommends you in the words of the answer |
| `linked` | yes / no | AI sends the reader to a page you own. Named without a link sends no one |
| `linked_instead` | a domain | The first source that is not you. That page holds your slot |
| `sources` | every source domain, in order | The raw evidence. Everything else is computed from it |

The gap between named and linked is the finding most teams have never seen.
In the Dec 1, 2026 test, ChatGPT named Gong in 23 of 25 answers and linked
gong.io in 2.

Autonomy: L2. It logs and scores. The user decides what the numbers mean.

## Input

- `audits/<brand>/profile.md` (brand, all owned domains, engines)
- `audits/<brand>/questions.csv` (from `/audit-questions`)

## Pick a mode

Ask which the user wants. Default to **manual** if they are not sure.

### A. Manual (no code, no keys, closest to what buyers see)

The user asks each question in ChatGPT and in Perplexity, in a private window,
logged out, so their history does not shape the answer. For each one they paste
back the answer and its sources (copying the whole response is fine).

- Work in batches of 5 questions so the user is never pasting for 20 minutes
  without seeing progress. Start with 5 non-brand questions.
- From each paste, extract: whether the brand is named in the answer text, every
  linked source domain in order, whether any is an owned domain.
- If a paste has no sources, log `sources` empty and note it. Do not guess.
- If Claude in Chrome is connected and the user agrees, you may open each
  question in a logged-out tab yourself and read the sources. Say which engine
  pages you opened.

### B. Perplexity API (faster, repeatable)

Needs `PERPLEXITY_API_KEY` in `.env`. The script needs a `query` column, so
write a temporary copy of `questions.csv` with `question` renamed to `query`, then:

```
python3 scripts/aeo_audit/aeo_audit.py batch \
  --input /tmp/<brand>-queries.csv --domain <main domain> \
  --company "<Brand>" --competitors "<rival1.com,rival2.com,rival3.com>" \
  --output audits/<brand>/raw/perplexity-<date>/
```

Read `raw-results-*.json` and write one `perplexity` row per question. This
reference script runs Perplexity only. It prints any engine it skipped. Run
ChatGPT in manual mode alongside it.

### Other engines

Gemini, Google AI Overviews, Copilot and Claude can be added the manual way. Each
is its own `engine` value. Label any engine in the profile that was not run as
**skipped** in the scorecard. A skipped engine is not a zero.

## Output 1: citation-map.csv

Append rows to `audits/<brand>/citation-map.csv` (template:
`audit/templates/citation-map.csv`). One row per question per engine:

```
run_date,id,question,group,engine,named,linked,linked_instead,winner_type,your_links,all_links,sources,notes
```

- `run_date`: YYYY-MM-DD, the day the questions were asked. Every run appends; never overwrite an older run.
- `engine`: `chatgpt`, `perplexity`, `gemini`, `google-aio`, `copilot`, `claude`.
- `named`: `n/a` when the engine returned sources and no answer text.
- `linked_instead`: first domain in `sources` that is not owned. Empty if every source is yours or there are none.
- `winner_type`: leave empty. `/audit-classify` fills it.
- `your_links`, `all_links`: counts from `sources` (one entry per link, repeats count).
- `sources`: domains separated by `; `, in the order the engine listed them.
- A domain is owned if it equals or ends with `.` plus any domain in the profile's
  main or owned list (so `help.gong.io` counts for `gong.io`).

## Output 2: scorecard.md

Compute from the rows of the latest `run_date` only. Show the formula next to each number.

| Measure | Formula |
|---|---|
| Named rate, per engine | rows with `named=yes` / rows where `named` is yes or no |
| Linked rate, per engine | rows with `linked=yes` / rows |
| Linked on any engine | questions with `linked=yes` on at least one engine / questions |
| Non-brand linked | same, for the 22 non-brand questions only |
| Source Control Rate | sum of `your_links` / sum of `all_links`, all engines |
| Top domains holding your slot | count of questions per `linked_instead` domain, top 5 |

Then list engines measured and engines skipped, and the questions where you are
not linked on any engine. Add one line: "One run on one day. This is a baseline,
not a ranking."

Tell the user the three numbers out loud: named rate, linked rate, Source
Control Rate. Then suggest `/audit-classify`.
