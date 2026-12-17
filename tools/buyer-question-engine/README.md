# Buyer Question Engine

**Turns the questions your buyers actually search for into a ranked list of what to make next.**

Most content plans start from a brainstorm. This starts from what buyers already typed: it pulls the
real searches that surfaced your site, turns them into distinct buyer questions, has Claude check
whether your site already answers each one, watches your competitors' sites, and writes a short
report of what to create, update or ignore, with the evidence and a reason for every call.

It's the engine SuperMarketers runs on itself every morning. The configs in `config/` are our real
ones (client names removed), so you can see exactly how it's tuned before you change it for yours.

```
LISTEN            DEDUPE                CHECK                    DECIDE
Search Console -> buyer questions   -> does our site answer   -> scored, explained,
competitor sites  (original wording,    it? Claude reads the     at most five actions
YouTube (opt.)    bots filtered out)    pages and says why       a week
```

## What you get

- `reports/daily-opportunities.md`: today's top opportunities, each with its evidence, why now,
  existing coverage, search data, competitor pages and a confidence level.
- `reports/weekly-buyer-questions.md`: new, growing, recurring and newly commercial questions.
- `reports/weekly-organic-brief.md`: what changed, what to create / update / distribute / ignore, at
  most five primary actions, and a positioning-gap check (how much of your search attention reaches
  the questions about what you actually sell).

## How it decides

- **Questions, not keywords.** Short keyword searches attach to a question; they never become one.
  Conversational searches (question-shaped or six-plus words) are treated as buyer questions.
- **Evidence classes.** Real buyer wording (`observed`) outranks wording inferred from public data,
  which outranks wording you wrote yourself (`hypothesis`, capped at 70 points). Persona templates
  that AI-visibility trackers push through Google are detected and downgraded.
- **Dedup in four levels:** exact text, synonyms, weighted similarity, and Claude only for the
  genuinely ambiguous pairs, asked "would answering A thoroughly also answer B for the same buyer?"
- **Coverage is judged, not matched.** Word matching shortlists five candidate pages; Claude reads
  them and returns strong / partial / weak / none with a one-line reason. Verdicts are cached and
  re-checked only when a page they relied on changes.
- **Positioning gates everything.** `config/positioning.yaml` says what you sell. A question's theme
  multiplies its score, so an off-positioning question can't win on search volume alone.
- **Every score is explained** ("Score 70 because: ...") and anything not measured is named, never
  guessed.
- **Failures are loud.** Each step reports ok, no change or FAILED; a broken connection never looks
  like a quiet week, and the report is still written.

## Quick start

Requirements: Python 3.10+, the [Claude Code](https://claude.com/claude-code) CLI signed in to a
Claude subscription (the engine never uses a metered API key), and a Google Search Console property.

```bash
cd tools/buyer-question-engine
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

1. **Point it at your site.** Edit `config/site.yaml`: `site_dir` (your site's built HTML),
   `base_url`, and the page types and brand terms.
2. **Say what you sell.** Edit `config/positioning.yaml` (themes, keywords, weights) and
   `config/competitors.yaml` (domains and sitemaps).
3. **Connect Search Console** (read-only OAuth). Create a Desktop OAuth client in Google Cloud,
   enable the Search Console API, then put `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET`
   in `.env`. Set `site:` in `config/gsc.yaml` (for a domain property: `sc-domain:example.com`).
   The first run opens a browser once for consent; the token is saved locally.
4. **Run it.**

```bash
.venv/bin/python -m buyer_question_engine daily      # full routine + reports/daily-opportunities.md
.venv/bin/python -m buyer_question_engine weekly     # + the two weekly reports
.venv/bin/python -m buyer_question_engine stats      # what's in the store
.venv/bin/python -m buyer_question_engine score --top 10
```

Other commands: `ingest FILE.jsonl` (add your own observations: sales-call questions, support
tickets), `inventory`, `coverage --judge`, `gsc`, `competitors`, `adjudicate`, `show`.

Schedule `scripts/run.sh daily` every morning (cron or launchd) and `scripts/run.sh weekly` once a week.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -t .
```

No network and no Claude calls: every external step is faked.

## What's not here

The store (`buyer_question_engine/data/`) starts empty and stays on your machine. AI-answer tracking
(which assistants mention you for which prompts) is not built in; `tools/prompt-tracker` in this repo
covers that.

Built by [SuperMarketers](https://supermarketers.ai), the AI marketing partner for B2B SaaS teams that
want more pipeline from the team they have. MIT licensed with the rest of this repo.
