---
name: repurpose
description: "Use when someone wants to turn one recorded call into a set of marketing assets. Triggers on: '/repurpose', 'repurpose this call', 'turn this recording into content', 'what can I make from this webinar', 'one call into a week of marketing', 'repurpose this Zoom', 'make everything from this podcast'. Works on any call: a sales call, a webinar, a lesson, a podcast, an internal demo. Runs the five stages in order with a human stop before anything ships: capture the call into a moment map, build the chosen asset families in parallel (video, site, social, email and audio), run every draft through the gates on a different model, then hand the user a ship list and a ledger row. Calls repurpose-capture, repurpose-longform, repurpose-shorts, repurpose-youtube, repurpose-site, repurpose-social, repurpose-email and repurpose-podcast. Each of those also runs alone."
metadata:
  version: 1.0.0
---

# Repurpose: one call in, every asset out

Stage: CAPTURE to IMPROVE · Level: L2 · Loop: sm-content

```
recording ─► CAPTURE ─► BUILD (parallel) ─► APPROVE ─► SHIP (human) ─► IMPROVE
             moments     video · site ·      gates on     ship list      ledger row
             facts       social · email      a different  + calendar     + lessons
                         · audio             model
```

This is a runbook, not a scheduler. It runs when someone calls it, stops for the
user at three points, and never posts, sends, uploads or deploys anything.

## The skills it calls

| Family | Skill | Makes | Needs |
|---|---|---|---|
| Capture | `repurpose-capture` | transcript, range, facts, moment map, chapters, questions | a transcript |
| Video | `repurpose-longform` | edited long-form cut, chapters, end card | video, ffmpeg, whisper.cpp |
| Video | `repurpose-shorts` | captioned 9:16 Shorts, one per moment | video, ffmpeg, whisper.cpp |
| Video | `repurpose-youtube` | title, thumbnail brief, description, pinned comment, Shorts titles | moments (cut is better) |
| Site | `repurpose-site` | blog post with real frames, AEO page, FAQ, glossary | moments; video for frames |
| Social | `repurpose-social` | LinkedIn series, carousel, stat cards, thread, Shorts captions | moments |
| Email | `repurpose-email` | attendee recap, newsletter, nurture sequence | moments |
| Audio | `repurpose-podcast` | trimmed, normalized episode and podcast metadata | audio or video, ffmpeg |

The three render skills share one media library
(`repurpose-longform/scripts/media.py`), so install them together. They also
need Chrome or Chromium, because on-screen text and captions are drawn as HTML
and overlaid (many ffmpeg builds ship without libass or drawtext). A full
35 minute call takes roughly 12 minutes to cut on a laptop, most of it
transcription.

## Settings and presets

Before asking anything, read `brain/REPURPOSE.md` if it exists (template:
`templates/repurpose/REPURPOSE.template.md`). It holds the user's channels and
counts, their one link and next step, the consent default, the video look and
spelling fixes. Only ask about what is blank there. If the file does not exist,
offer to create it from the answers to Stop 1, so the next run asks nothing.

Then pick the preset for this call type from `templates/repurpose/presets/`
(`webinar.md`, `sales-call.md`, `podcast.md`, or the user's own). The preset
decides the consent rule, which moment types capture looks for, which assets
are made by default, and any extra gate checks. It overrides the defaults in
this file. The user's settings override the preset.

The overview for humans is `docs/repurpose.md`.

## Stop 1: what are we working with

Ask, in one message (skip anything the settings file already answers):

0. **The call type.** Webinar, sales call, podcast, or another preset.
1. **The files.** Paths to the recording, audio, transcript, chat. Zoom cloud
   recordings come as mp4, m4a, `.transcript.vtt`, `.cc.vtt` and a chat txt.
   Fathom and Circleback: export the transcript as text. A transcript alone
   still gets site, social and email.
2. **Consent.** Who else is on the call, and may they be named or quoted?
   Default: no. Their questions can appear unnamed.
3. **Which families.** Default is all five. Show the table above so the user
   sees what each needs.
4. **The one resource** every asset points to, with its URL, if there is one.
5. **The one next step** for the audience (book a call, register, download).

Check `brain/CONTEXT.md`, `brain/BRAND.md` and `brain/ICP.md` exist. If they do
not, stop and build them first (`/build-brand-brain`). Say why: every draft
reads them, and nothing downstream beats them. If the user wants a first run
anyway, use what they point you to (a voice guide, their best posts, their
site's about page), say in the campaign README which file stood in for each
Brain file, and mark the drafts `VOICE: PROVISIONAL`.

## Stage 1: CAPTURE

Run `repurpose-capture`. It writes the campaign folder:

```
campaigns/YYYY-MM-DD-<slug>/
  source.json transcript.json transcript.txt range.json
  facts.md moments.json moments.md chapters.md questions.md
```

## Stop 2: confirm the moment map

Show the user the top moments (title, time, quote, score), the talk range, any
`UNVERIFIED` facts, and which moment you plan to use for which asset. This is
the cheapest place to change direction. Wait for a yes.

## Stage 2: BUILD, in parallel

Run the chosen families as parallel subagents. Each reads the same campaign
folder and writes only to its own subfolder, so they cannot collide:

| Order | Runs | Why |
|---|---|---|
| First wave | `repurpose-longform`, `repurpose-shorts`, `repurpose-podcast`, `repurpose-site`, `repurpose-social`, `repurpose-email` | independent of each other |
| Second wave | `repurpose-youtube` | needs the cut's chapter times and the rendered Shorts |
| Then | `repurpose-social` Shorts captions | needs `video/shorts.md` |

Each subagent gets: the campaign path, the families it owns, the resource URL,
the next step, the consent decision, and the instruction to mark every number
with its fact ID and every gap `[NEEDS SOURCE]`.

## Stage 3: APPROVE

Nothing reaches the user until it has passed `gates/`. For every written
draft:

1. **Deterministic pass first.** Grep for em dashes, the banned words, and
   `[NEEDS SOURCE]`. Any hit fails the draft back to its build skill.
2. **Voice:** `voice-validator` against `brain/BRAND.md`.
3. **Source and fabrication, cross-model.** A checker on a different model
   family from the writer (`aeo-cross-model-reviewer` (`.claude/agents/aeo-cross-model-reviewer.md`) for pages; the same
   instructions for posts and emails) reads each draft with only `facts.md`
   and `transcript.txt`. It lists every number, name and quote and marks each
   SUPPORTED or NOT FOUND. One NOT FOUND fails the draft. If no model from
   another family is available (no API key, tool blocked), do not run the
   check on the writer's model: mark the gate PENDING, save the checker
   prompt to `approve/checker-prompt.md` for the user to paste into another
   model, and mark no draft READY.
4. **Fit and risk:** `gates/fit.md`, `gates/risk.md`. Anything naming another
   company, a customer or a person on the call is flagged for a named human.

For media: play each Short and the first 2 minutes of the long-form, and check
the captions against the transcript. Note any frame that shows private
information.

Write `gates.md`: one row per asset, each gate PASS or FAIL with the reason.
A failed asset goes back to its build skill once with the reason attached. If
it fails twice, it goes to the user marked FAILED with the reason. It is never
quietly fixed.

**Want to see the checker work?** Before the gate pass, add one sentence with
a number that is not in `facts.md` to a copy of one draft. The deterministic
pass misses it; the cross-model checker should catch it. If it does not, the
checker is not reading `facts.md`; fix that before trusting any PASS.

## Stop 3: SHIP is the user's

Write `README.md` in the campaign folder:

- An inventory table: asset, file, status (READY, NEEDS USER, FAILED), the
  gate result
- What the user has to do: watch, approve, upload, post, send, deploy
- A two-week calendar: long-form and blog on day 1 with the anchor post; one
  Short every one or two days after; recap email within 48 hours of the call;
  newsletter in the next issue
- Every link that is still a placeholder

The user posts, sends, uploads and deploys. If a posting tool is connected
(Postiz, Buffer, beehiiv), offer to save drafts there. Do not schedule.

## Stage 4: IMPROVE

- Write a row per asset with status `staged` when the user approves it, and
  change it to `shipped` with the date when it goes live. Only `shipped` rows
  count. Append them to `ledger/LEDGER.md` for each asset that ships: date, artifact,
  where, gate result. Leave hours and results empty until they are measured.
- Every edit the user makes to a draft is a lesson. Run `compound` on it so the
  next run does not repeat the mistake.
- Two weeks after launch, read the results per channel (tracked links or
  `utm_source`) and write what to make more of next time in the campaign README.

## Rules

- Never fabricate a metric. Measured or absent.
- Quotes are verbatim. Other people on the call are never named or quoted
  without consent recorded in `range.json`.
- No em dashes. None of: seamless, powerful, cutting-edge, unlock, supercharge,
  leverage, AI-powered, revolutionize.
- Nothing is posted, sent, uploaded, scheduled or deployed by this skill.
