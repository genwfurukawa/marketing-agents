# Run an AI visibility audit

Find out where you show up when buyers ask ChatGPT and Perplexity, who holds the
answer when you don't, and the five fixes worth making this month. Built for the
Maven Lightning Lesson "Where do you show up in AI search?" (Dec 3, 2026).

Everything runs in [Claude Code](https://claude.com/claude-code) on your machine.
No account with us, no platform, nothing phones home.

## Getting started

```bash
git clone https://github.com/genwfurukawa/marketing-agents.git
cd marketing-agents
claude
```

Then type:

```
/ai-visibility-audit
```

It asks for your brand, site, buyer and three rivals, then walks the steps below
one at a time. Stop whenever you like; run it again and it picks up where you left off.

Want to see it work first? Run `/audit-classify audit/example/gong` on the worked example.

## The steps

| # | Step | Command | Time | You get |
|---|---|---|---|---|
| 1 | Write the questions | `/audit-questions` | 5 min | 25 buyer questions in five groups |
| 2 | Run and track | `/audit-run` | 30 to 45 min manual, 5 min with the API | Citation map: named, linked, who holds the slot. Scorecard: named rate, linked rate, Source Control Rate |
| 3 | Who holds your slot | `/audit-classify` | 5 min | Each loss tagged rival page, best-X list, how-to guide or review/community, with the play for each |
| 4 | Their page vs yours | `/audit-gap` | 5 min per page | The checks the winning page passes and yours fails |
| 5 | Cluster the losses | `/audit-cluster` | 5 min | Groups of questions one page could win |
| 6 | Check your site | `/audit-site-check` | 15 min | The 25 checks, yes or no, with evidence |
| 7 | Rank the fixes | `/audit-fixes` | 5 min | Fixes scored by questions affected x winnable x effort. Your top 5 and a summary |
| 8 | Check the summary | `/audit-checker` | 2 min | A different model checks every number against the map. PASS or FAIL |
| 9 | Re-measure | `/audit-remeasure` | every 30 days | What changed, and which fixes line up with it |

## What you need

- Claude Code.
- Logged-out private windows of ChatGPT and Perplexity, for the manual run. No API keys needed.
- Optional: `PERPLEXITY_API_KEY` in `.env` to run Perplexity by script (`scripts/aeo_audit/`).

## The fundamentals, in five lines

1. **Named is not linked.** AI can recommend you by name and send every click to someone
   else's page. In the Dec 1 test, ChatGPT named Gong in 23 of 25 answers and linked
   gong.io in 2. Track both.
2. **Every answer has a slot, and a page holds it.** When you are not linked, the first
   source that isn't you is the page you have to beat or join.
3. **The type of page that wins decides the play.** A rival's comparison page needs your
   own better page. A best-X list needs an email to its author. A Reddit thread needs you
   in it as yourself.
4. **AI lifts passages, not pages.** Answer in the first 60 words, headings in the buyer's
   words, a table, numbers with a named source, a recent date. Then make sure AI crawlers
   can read the page at all.
5. **Maker is not checker, and one run is a baseline.** A different model checks the
   summary before anyone acts on it. Re-measure monthly and report the change, never a rank.

The one number to track over time: **Source Control Rate** = links to your domains ÷
all links, across every answer.

## Files

Your audit lives in `audits/<brand>/`, which git ignores so your data stays local.

| File | Written by | Holds |
|---|---|---|
| `profile.md` | `/ai-visibility-audit` | Brand, site, all owned domains, buyer, rivals, engines |
| `questions.csv` | `/audit-questions` | `id,question,group` |
| `citation-map.csv` | `/audit-run` | One row per question per engine per run date |
| `scorecard.md` | `/audit-run` | Named rate, linked rate, Source Control Rate |
| `classify.md` | `/audit-classify` | Winner types, top domains, plays |
| `gaps.md` | `/audit-gap` | Winner vs your page, check by check |
| `clusters.md` | `/audit-cluster` | Question clusters and the page for each |
| `site-check.csv` | `/audit-site-check` | The 25 checks |
| `fixes.csv`, `summary.md` | `/audit-fixes` | Ranked fixes and the summary |
| `checker.md` | `/audit-checker` | The checker's verdict |
| `remeasure-YYYY-MM-DD.md` | `/audit-remeasure` | The month-over-month change |

Templates for each are in `audit/templates/`. The 25 checks are in `audit/checklist.md`.
A real worked example (Gong, Dec 1, 2026) is in `audit/example/gong/`.

## Rather use a spreadsheet?

The same audit runs without Claude Code in the Google Sheet kit from the lesson:
questions, citation map, checklist, top 5 fixes and both prompts, one tab each.
