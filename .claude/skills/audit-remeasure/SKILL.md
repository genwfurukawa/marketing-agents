---
name: audit-remeasure
description: "Re-run the same audit questions 30 days later, the same way, and report what changed: named, linked and Source Control Rate per engine, questions won and lost, who took or gave up each slot, and which shipped fixes line up with the change. Triggers on: 're-measure the audit', 'monthly AI visibility check', 'did my fixes work', 'compare to last month', 'citation decay', '/audit-remeasure'. Step 9 of /ai-visibility-audit. Writes remeasure-YYYY-MM-DD.md."
metadata:
  version: 1.0.0
  stage: IMPROVE
  autonomy: L2
---

# Re-measure

The first audit is a baseline. The second one is the first result. Re-run the
same questions, on the same engines, the same way, every 30 days.

Autonomy: L2. It re-runs and drafts the comparison. The user reads it and decides
what changes next month. This repo has no scheduler: put the date in your calendar.

## Rules that keep the comparison honest

- **Same questions.** Do not edit `questions.csv` between runs. New questions go in
  a new set, reported separately.
- **Same engines, same mode.** Manual vs API answers differ. If the mode changed,
  say so at the top.
- **Report the change, never a rank.** AI answers vary run to run. A move of one or
  two questions on 25 is noise until it holds for two runs. Say that when it applies.

## Method

1. Run `/audit-run` with the same `questions.csv`. It appends rows with today's
   `run_date` to `citation-map.csv`.
2. Run `/audit-classify` on the new rows only.
3. Compare the new run with the previous `run_date`:
   - Named rate, linked rate and Source Control Rate per engine, then and now, with fractions
   - Questions you newly link on, and questions you stopped linking on
   - For each question whose `linked_instead` changed: who held it then, who holds it now
4. Read `fixes.csv`. For each fix with `status=done`, list the questions it targeted
   and whether those changed. Lining up is not proof the fix caused it. Say "lines up with", not "caused".
5. If the repo's ledger is in use, add one line to `ledger/LEDGER.md` per shipped fix
   with the measured change.

## Output: remeasure-YYYY-MM-DD.md

The comparison table, the won and lost lists, the fixes that line up, and the
next re-measure date (30 days out). Run `/audit-checker` on it before sharing.
