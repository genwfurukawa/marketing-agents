# Marketing Agents

**The open subset of the system [SuperMarketers](https://www.supermarketers.ai) installs, runs and hands over.**

Most AI marketing work starts from an empty prompt. Someone describes the company
again, pastes in a few links, and hopes. The output comes back generic because the
input was.

This repo is the other approach, in the open: a shared memory every agent reads from
before it makes anything, a voice pulled out of your own best writing, and gates that
check the work before a human ever sees it.

Same models everyone else is using. Different input.

## The picture is the codebase

Five stages, one shared Brain. Every directory here is a piece of it.

```
CAPTURE -> BUILD -> APPROVE -> SHIP -> IMPROVE
                                          |
                    (what you learn feeds back into CAPTURE and BUILD)
```

| Stage | Clock | What it does |
|---|---|---|
| **CAPTURE** | Continuous, ranked weekly | Expertise and signals become source-linked knowledge and a ranked queue. The judgment stage. |
| **BUILD** | Daily | Queue items become drafts. Volume happens here. |
| **APPROVE** | Per artifact | Gates that stop bad output, then one human decision |
| **SHIP** | Daily | Publish and distribute, which are not the same act |
| **IMPROVE** | Weekly + monthly | Not a report, an input. It rewrites what CAPTURE ranks next. |

The agents live in `.claude/`, where Claude Code can find them. `brain/`, `loops/`,
`gates/` and `ports/` are the map: what each agent is for, which stage it belongs to,
and how much of the work it actually takes off you. [`MAP.md`](MAP.md) is the index.

**The Brain is not a stage.** It is the substrate every stage reads from before it
does anything. If it is wrong, everything downstream is confidently wrong. That is
why `brain/` comes first in this repo and why the capture guides live there.

**APPROVE is its own stage, not a step inside BUILD.** Three reasons. It makes the
trust boundary visible, so you can see exactly where judgment sits. It enforces
maker is not checker: the agent that built the output never declares it done. And it
is the one place a human is required, which is what makes the rest safe to automate.

> A human marketing team runs one loop per quarter. An agentic system runs this one
> continuously, at five different speeds at once. That mismatch, not the tooling, is
> what changes the output.

## Four things, and all of them are yours

| | What it is | Where |
|---|---|---|
| **The Brain** | The memory the system reads from | `brain/` |
| **The Voice** | How you sound, extracted from your own best work | `brain/BRAND.md` |
| **The Gates** | Source, fabrication, voice, structure, fit, risk. Checked before anyone reads it. | `gates/` |
| **The Ledger** | What shipped, what it replaced, what it produced | `ledger/` |

Nothing here phones home, runs on our platform, or expires. Clone it and it is yours.

## Start here

```bash
git clone https://github.com/genwfurukawa/marketing-agents.git
cd marketing-agents
```

Open it in [Claude Code](https://claude.com/claude-code), then work through
`brain/` first. Building the Brain before you generate anything is the whole point.
Skipping to `loops/` gets you the same generic output you already have.

## Run an AI visibility audit

Want to know where you show up when buyers ask ChatGPT and Perplexity, and what to
fix first? That runs on its own, no Brain needed. Clone the repo, open Claude Code
in it, and type:

```
/ai-visibility-audit
```

It walks nine steps: write 25 buyer questions, run them and log who gets named and
linked, classify who holds each slot, compare their page with yours, cluster the
losses, run the 25-point site check, rank the fixes, check the summary with a
different model, and re-measure in 30 days. The guide is [`audit/README.md`](audit/README.md).

## Run the monthly AI search work

The audit tells you where you stand. These eight skills are the work that comes after it,
the same jobs an AI search engagement does every month. Each one reads your client config
and voice guide, cites the file behind every claim, and stops at a draft. None of them
publishes, sends or deploys.

| Skill | Say | What you get |
|---|---|---|
| [`site-fix-list`](.claude/skills/site-fix-list/SKILL.md) | "build the fix list" | One ranked list of site changes from your crawl, Search Console and AI-crawler reads |
| [`page-refresh`](.claude/skills/page-refresh/SKILL.md) | "this page is stuck on page two" | A rewrite of a page that half-wins its query, plus new title and meta. Same URL. |
| [`ai-answer-fix`](.claude/skills/ai-answer-fix/SKILL.md) | "ChatGPT says the wrong thing about us" | Each wrong claim traced to the page it was learned from, and the fix drafted there |
| [`offsite-placements`](.claude/skills/offsite-placements/SKILL.md) | "get us listed" | The third-party pages AI cites for your buyer questions, and a pitch for each |
| [`competitor-watch`](.claude/skills/competitor-watch/SKILL.md) | "what did competitors ship this week" | A two-minute note on what rivals shipped and what it got them in Google and AI answers |
| [`trend-page`](.claude/skills/trend-page/SKILL.md) | "react to this news" | A primary-sourced page on what fresh news means for your buyers, inside 24 hours |
| [`free-tool-builder`](.claude/skills/free-tool-builder/SKILL.md) | "build a free tool" | A calculator, checker or page set picked from real search demand, built on a branch |
| [`conversion-test`](.claude/skills/conversion-test/SKILL.md) | "A/B test this page" | One test a month, with the metric and sample size fixed before launch |

Drafts use the frontmatter in [`templates/engine/draft.md`](templates/engine/draft.md).
`ai-answer-fix` checks answers against a truth file you fill once from
[`templates/engine/truth.md`](templates/engine/truth.md).

## Find what to write next

[Buyer Question Engine](tools/buyer-question-engine/README.md) turns the searches that already
surface your site into a ranked list of what to create, update or ignore. It pulls Search Console,
groups searches into distinct buyer questions, has Claude read your pages to judge whether you
already answer each one, watches competitor sitemaps, and writes a daily and weekly brief with the
evidence and a reason behind every call. The configs are the ones SuperMarketers runs on itself.

## The Autonomy Ladder

Every agent in this repo is tagged L1 to L4, because "AI agent" on its own tells you
nothing about who is still doing the work.

| Level | Name | What it means | Human role |
|---|---|---|---|
| **L1** | Suggests | Surfaces options, ranks, flags. Decides nothing. | Decides everything |
| **L2** | Drafts | Produces the artifact. Never publishes. | Edits and ships |
| **L3** | Ships with approval | Publishes on a click. Human is a gate, not an editor. | Approves |
| **L4** | Autonomous | Runs unattended inside defined bounds. | Audits the log |

**Two thirds of marketing work is suggest or draft.** Most vendors imply L4. See
[`AUTONOMY.md`](AUTONOMY.md) for every agent scored, with the method, so you can
check it rather than take our word for it.

## What is not here

The orchestration layer that runs these on a schedule, picks the next move and drives
it to the APPROVE gate. The review layer above the gates. Those are what SuperMarketers
runs for clients, and keeping them out is deliberate rather than coy: this repo is
useful on its own and does not depend on them.

Also not here, on purpose: any scraper. Extraction is commodity and it will get your
account restricted. The judgment on top of the data is the only part worth owning, so
that is the part we publish. See `loops/sm-demand/`.

## Where does it break for you?

Capture, Build, Approve, Ship, or Improve. Tell us which and we will tell you what we would do
first: [supermarketers.ai](https://www.supermarketers.ai)

## License

[MIT](LICENSE). Use it, fork it, run it for your own brand or your clients.

Built by [Gen Furukawa](https://www.linkedin.com/in/genfurukawa) at SuperMarketers.
Operators, not an agency.

## Open-source prompt tracking

[SuperMarketers Prompt Tracker](tools/prompt-tracker/README.md) is a local-first dashboard and API runner for buyer-question research. Read the [public PRD](docs/prds/prompt-tracker.md) to learn the architecture, evidence rules and roadmap. Four model/provider routes are distinguished from consumer apps and Google AI Overviews.

## Open-source video editing

[edit-recording](tools/edit-recording/README.md) is a Claude Code skill that edits a raw recording from its transcript: it cuts retakes and false starts, shortens long pauses, sets YouTube loudness, checks its own cuts, and adds captions, a lower third and an end card generated from your brand config. It runs locally on ffmpeg, whisper.cpp and HyperFrames.
