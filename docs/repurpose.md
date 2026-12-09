# Repurpose: one call into a week of marketing

Most AI marketing starts from an empty prompt, so it comes back generic. A
recorded call already holds what the prompt is missing: the buyer's questions,
your real examples, your numbers and how you actually talk. This guide shows how
to turn any call into a set of assets, checked before you read them.

## The process

```
1. Pick one call  ─►  2. Pull moments + facts  ─►  3. Pick 3 assets  ─►  4. Check  ─►  5. Ship one, log it
                                                                                             │
                              what you changed feeds the next run  ◄─────────────────────────┘
```

| Step | What you do | What you get | Why it matters |
|---|---|---|---|
| 1. Pick one call | Choose a call with something worth saying. Export the transcript (video too, if you want clips). | The source files | Every asset is only as specific as the call |
| 2. Pull moments and facts | Turn the transcript into a ranked list of moments (a stat, a demo, a definition, a question, a story) and a facts file where every number has a source line | `moments.md`, `facts.md` | This step makes everything after it specific and checkable |
| 3. Pick three assets | Start with the channels your buyers actually read. Each asset carries one moment. | Drafts | Three good assets beat sixteen average ones |
| 4. Check | A deterministic pass (banned words, missing sources), then a checker on a *different* model that reads each draft against the facts file only | A pass or fail per draft, with reasons | The writer never checks its own work |
| 5. Ship one and log it | You approve, revise or kill. Write a ledger row. Every edit you made becomes a lesson for the next run. | One live asset, one lesson | This is what makes run ten better than run one |

The call type changes what step 2 looks for:

| Call type | Look for | Usually becomes | Preset |
|---|---|---|---|
| Webinar, lesson, talk | stats, steps, demos, definitions | video, Shorts, blog, LinkedIn, recap email | [`webinar.md`](../templates/repurpose/presets/webinar.md) |
| Sales call | objections, triggers, buyer language, proof gaps | FAQ, answer page, objection log, follow-up email. Never public quotes from the prospect. | [`sales-call.md`](../templates/repurpose/presets/sales-call.md) |
| Podcast, interview | guest stories, disagreements, advice | episode, guest clips, show notes, guest share kit | [`podcast.md`](../templates/repurpose/presets/podcast.md) |

## Three ways to run it

Start with the simplest that fits how often you do this.

### 1. No code: a Claude Project (one call a month)

1. Create a Claude Project. Add your best writing, so Claude has your voice,
   and a short note on who you sell to.
2. Upload the call transcript.
3. Save three prompts and run them in order:
   - **Moments:** "List the 10 strongest moments in this transcript. For each:
     start time, type (stat, demo, definition, step, question, story), the exact
     quote, and any number with where it came from. Do not name anyone except
     me."
   - **Draft:** "Using moment N only, write a LinkedIn post / newsletter
     section / blog outline. Use only numbers from the moments list."
   - **Check:** paste the draft and the moments list into a *different* model
     (ChatGPT, Gemini). "List every number, name and quote in this draft. Mark
     each SUPPORTED or NOT FOUND against the moments list."
4. Edit, post, and keep a list of what you had to fix. Add that list to the
   project so the next run starts from it.

### 2. Claude Code with these skills (one call a week or more)

```bash
git clone https://github.com/genwfurukawa/marketing-agents
cd marketing-agents
claude
> /repurpose ~/Downloads/my-call.transcript.vtt
```

`/repurpose` stops for you three times: what's on the call and who agreed to
what, the moment map, and before anything ships. It never posts, sends or
uploads. Each step also runs alone:

| Skill | Makes |
|---|---|
| `repurpose-capture` | transcript, facts, moment map, chapters, questions |
| `repurpose-longform` | edited long-form video, chapters, end card |
| `repurpose-shorts` | captioned vertical clips |
| `repurpose-podcast` | episode audio and podcast metadata |
| `repurpose-youtube` | title, thumbnail brief, description, pinned comment |
| `repurpose-site` | blog post with real frames, answer page, FAQ |
| `repurpose-social` | LinkedIn series, carousel, stat cards, thread |
| `repurpose-email` | recaps, newsletter section, nurture sequence |

The written skills need only a transcript. Video and audio need ffmpeg, a
whisper.cpp model and Chrome or Chromium.

### 3. Your own version (a team, or many calls)

Make the skills yours without editing them:

1. **Settings.** Copy [`templates/repurpose/REPURPOSE.template.md`](../templates/repurpose/REPURPOSE.template.md)
   to `brain/REPURPOSE.md`. Set your channels and how many of each, your one
   link, your next step, your consent rule, your video look and your spelling
   fixes. The skills read it first and only ask about what is blank.
2. **Presets.** Pick a call type per run, or write your own preset in
   `templates/repurpose/presets/`: what to look for, what to make, what never
   to publish.
3. **Your own asset types.** Add a recipe file in
   `templates/repurpose/recipes/` (structure, length, rules, an example) and
   list it in `REPURPOSE.md`. A sales one-pager, a Slack update, a release
   note: anything with a repeatable shape.
4. **The Brain.** `brain/CONTEXT.md`, `brain/BRAND.md` and `brain/ICP.md`.
   Every draft reads them. They are the difference between "an AI wrote this"
   and "this sounds like us."

## Rules that hold in every version

- Never invent a number. Measured, sourced, or left out.
- Other people on a call are never named or quoted without their consent.
  Their questions can appear unnamed.
- The writer never checks its own work. Use a different model for the check.
- Nothing posts by itself. A person decides what ships.
