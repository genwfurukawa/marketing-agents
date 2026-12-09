---
name: ai-visibility-audit
description: "Start here for a complete AI search visibility (AEO) audit. Walks the whole audit in order: set up the profile, write 25 buyer questions, run them in ChatGPT and Perplexity, log named / linked / top source, classify who holds each slot, find the gaps, rank the fixes, run the checker, and schedule the re-measure. Triggers on: 'run an AI visibility audit', 'AEO audit', 'where do I show up in AI search', 'audit my site for ChatGPT', 'start the audit', '/ai-visibility-audit'. Resumes where you left off by reading the audit folder."
metadata:
  version: 1.0.0
  stage: CAPTURE
  autonomy: L1
---

# AI Visibility Audit (start here)

One command that runs the whole audit, one step at a time. Each step is also its
own skill, so you can re-run any step on its own later.

Autonomy: L1. It measures and recommends. It changes nothing on your site.
Stage: CAPTURE. What it finds feeds BUILD (pages to write) and IMPROVE (the monthly re-measure).

## The steps

| # | Step | Skill | Writes |
|---|---|---|---|
| 0 | Profile | this skill | `audits/<brand>/profile.md` |
| 1 | Questions | `/audit-questions` | `questions.csv` |
| 2 | Run and track | `/audit-run` | `citation-map.csv`, `scorecard.md` |
| 3 | Who holds your slot | `/audit-classify` | `winner_type` column, `classify.md` |
| 4 | Gap: their page vs yours | `/audit-gap` | `gaps.md` |
| 5 | Cluster the losses | `/audit-cluster` | `clusters.md` |
| 6 | Site checklist (25 checks) | `/audit-site-check` | `site-check.csv` |
| 7 | Rank the fixes | `/audit-fixes` | `fixes.csv`, `summary.md` |
| 8 | Checker | `/audit-checker` | `checker.md` |
| 9 | Re-measure in 30 days | `/audit-remeasure` | `remeasure-YYYY-MM-DD.md` |

Full guide and file formats: `audit/README.md`.

## How to run it

1. **Find or make the audit folder.** Ask for the brand name. The folder is
   `audits/<brand-slug>/` (lowercase, hyphens). `audits/` is git-ignored, so the
   user's data never gets pushed by accident. If the user just wants to practise,
   point them at `audit/example/gong/` and skip to step 3.
2. **Resume, don't restart.** List what is already in the folder and start at the
   first step whose output is missing. Say which step you are starting at and why.
3. **Profile.** If `profile.md` is missing, copy `audit/templates/profile.md` and
   fill it by asking the user, one short message with all the blanks. Do not guess
   rivals or owned domains. Ask. Owned domains matter: a help center or product
   site you forget to count makes your numbers look worse than they are.
4. **Run each step's skill in order.** After each step, show the one number or
   finding it produced, then ask "Next step?" before going on. The user is often
   following along live; do not run four steps in silence.
5. **Before anything leaves the folder** (a summary in a deck, an email, a client
   report), run `/audit-checker`. The skill that wrote the summary never checks it.
6. **End** by telling the user the date to re-measure (30 days from the run date)
   and the exact command: `/audit-remeasure audits/<brand-slug>`.

## Rules for every step

- Never invent a number. Every figure comes from `citation-map.csv` or a page you
  actually fetched. If something was not measured, say "not measured".
- Label every engine as measured or skipped. A skipped engine is not a zero.
- Report change over time, never a "rank". One run on one day is a baseline.
- No em dashes in anything you write for the user.
