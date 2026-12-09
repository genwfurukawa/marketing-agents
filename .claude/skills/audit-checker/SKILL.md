---
name: audit-checker
description: "Check an AI visibility audit summary before anyone acts on it: a different model than the one that wrote it compares every number, name, ranking and outcome against the citation map and marks each SUPPORTED, WRONG or NOT IN SOURCE, ending in PASS or FAIL. Triggers on: 'check the audit', 'run the checker', 'verify the summary', 'fact-check my audit', 'is this summary right', '/audit-checker'. Step 8 of /ai-visibility-audit. Writes checker.md."
metadata:
  version: 1.0.0
  stage: APPROVE
  autonomy: L1
---

# Audit checker

The AI that writes the summary is not the AI that checks it. A model does not
catch what it just rationalised. This is `gates/fabrication.md` applied to an audit.

In the Dec 1, 2026 test, a planted summary said Gong's site was "cited in 40% of
ChatGPT answers" when the map said 2 of 25. A separate checker caught it.

Autonomy: L1. It flags. It never edits the summary and never declares it done
on the writer's behalf.

## Input

- The draft: `summary.md` (or any text the user pastes: a slide, an email)
- The source: `citation-map.csv` (and `scorecard.md`, which must itself match the map)

## Run it on a different model

Spawn a subagent on a different model than the one that wrote the draft (if Opus
wrote it, check with Sonnet, or the reverse). Give it only the source, the draft
and the prompt below. Not this conversation. If you cannot switch models, tell
the user to paste the prompt into a different AI (ChatGPT, Gemini) and say why.

```
You are checking an AI visibility audit before anyone acts on it. You did not write it.

Source: the citation map below (CSV). It is the only evidence.
Draft: the summary below.

For every sentence in the draft that states a number, a name, a ranking or an outcome:
1. Find the row(s) in the source that support it.
2. Mark it SUPPORTED (quote the rows), WRONG (give the correct figure from the source), or NOT IN SOURCE (the source can't confirm or deny it).
Rounding counts. "About half" from a source that says 38% is WRONG. A prediction is NOT IN SOURCE.

End with one line: PASS if every claim is SUPPORTED, otherwise FAIL and the number of problems.

--- SOURCE ---
[citation-map.csv]

--- DRAFT ---
[summary.md]
```

## Output: checker.md

The checker's output verbatim, which model checked, which model wrote the draft,
and the date. If FAIL, list each problem with the fix from the source. The user
(or the writer, in a new pass) edits the summary, then run the checker again. Only
PASS goes into a deck, an email or a report.
