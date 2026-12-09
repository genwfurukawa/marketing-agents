---
name: repurpose-capture
description: "Use when turning a recorded call into source material for content. Triggers on: 'capture this call', 'mine this recording', 'pull the moments from this transcript', 'what's usable in this call', 'make a moment map', or as step 1 of /repurpose. Takes any call (Zoom, Meet, Teams, Fathom, Circleback, a webinar, a podcast) and writes a campaign folder: a normalized transcript, the talk range, a facts file with a source line per number, and a ranked moment map that every repurpose-* skill reads. Writes no public copy. For the full call-to-assets run, see repurpose."
metadata:
  version: 1.0.0
---

# Repurpose: Capture

Stage: CAPTURE · Level: L2 · Loop: sm-content

One call in, one campaign folder out. Every other `repurpose-*` skill reads what
this skill writes, so its job is accuracy, not polish. A moment that is not in
the transcript does not exist. A number that is not in `facts.md` does not ship.

## Settings and presets

Read `brain/REPURPOSE.md` first if it exists: consent default, campaign folder,
spelling fixes and names for transcription. Then read the preset for this call
type in `templates/repurpose/presets/`. The preset can add moment types (a
sales call adds `objection`, `trigger`, `language`, `proof-gap`; a podcast adds
`disagreement`, `advice`) and tighten consent. Use the preset's types alongside
the standard ones below.

## Input

Ask for whatever is missing, then stop asking:

1. **The recording files.** Any of: video (mp4, mov), audio (m4a, mp3, wav),
   transcript (vtt, srt, whisper json, or timestamped text), chat log. A
   transcript alone is enough for the written skills. Video skills need the video.
2. **A campaign slug.** Short, kebab-case, named for the main finding
   (`named-not-cited`), not the date. One slug on every channel.
3. **Who else is on the call, and consent.** Other speakers are excluded from
   public assets unless the user says they agreed. Default: their words can be
   paraphrased as an unnamed question ("one attendee asked..."), never quoted
   by name.

Where the campaign folder goes is the user's call. Default:
`campaigns/YYYY-MM-DD-<slug>/` in the working directory.

## Steps

### 1. Normalize the transcript

Run from the marketing-agents root (or use the absolute path to the script):

```bash
python3 .claude/skills/repurpose-capture/scripts/normalize_transcript.py <transcript> <campaign>
```

Writes `transcript.json` (segments in seconds, plus word timings when the input
has them) and `transcript.txt` (`[MM:SS] Speaker: text`, the file you read).
Segments are merged into readable blocks, so they are too coarse to cut clips
on. Zoom VTT has no word timings; the video skills get word times from
whisper (`repurpose-longform/scripts/longform.py words`). It prints speaker counts. Check them: a call with one speaker label for two
people needs the user to say who is who.

Write `source.json` with absolute paths to every file you were given:

```json
{"video": "...", "audio": "...", "transcript": "...", "chat": "..."}
```

### 2. Set the range

Read `transcript.txt` start to finish. Find where the real content starts
(after "can everyone hear me") and ends (before goodbyes). Ask the user whether
Q&A and other speakers are in or out. Write `range.json`, then re-run the normalizer so it also writes
`transcript-talk.txt`: the talk range only, without excluded spans or
excluded speakers. Show that file on screen and give it to checkers;
`transcript.txt` still holds the whole call, names included. `range.json`:

```json
{"talk_start": 95, "talk_end": 1840, "exclude": [[1205, 1260]], "exclude_speakers": ["Attendee Name"], "notes": "Q&A excluded at user's request"}
```

### 3. Pull facts

Every number, named result, date, price and quote that could appear in public
copy becomes a numbered fact in `facts.md`:

Drafts reference facts with a fact map in a header comment, not inline, so a
reader cannot tell sourced lines from unsourced ones by looking:
`<!-- facts: "23 of 25" = F1; "cited on 3" = F2 -->`. A number with no fact
is written `[NEEDS SOURCE]` in the text.

```markdown
F1. Brand X is named in 23 of 25 ChatGPT answers to category questions.
    Source: transcript 07:56; the speaker's Dec 1 scan (one run). Verify against: <file or link if the user has it>
```

Rules:
- Copy numbers exactly as said. If the speaker misspoke and a data file says
  otherwise, the data file wins and you note the conflict.
- A number with no source the user can point to gets `Status: UNVERIFIED`.
  The gate will block any asset that uses it.
- No rounding, no "about", no combining two numbers into a new one.

### 4. Build the moment map

A moment is a stretch of the call that stands on its own. Look for these types:

| type | What it is | Usually becomes |
|---|---|---|
| `hook` | The single most surprising claim or result | Short 01, post 1, thumbnail, subject line |
| `stat` | One number with its context | Stat card, Short, LinkedIn post |
| `demo` | Something shown on screen | Blog frames, long-form chapter, Short with screen |
| `definition` | A term explained in plain words | Glossary page, carousel slide |
| `step` | One step of a method | Carousel slide, nurture email, chapter |
| `question` | A question from an attendee or prospect | FAQ, AEO page, next-video idea |
| `story` | A before/after or a mistake with a lesson | LinkedIn post, newsletter lead |

For each moment, write the exact start and end (seconds, from the transcript),
a working title in the speaker's words, the strongest quote verbatim, the fact
IDs it relies on, and which assets it suits. Write both:

- `moments.json`: the contract the other skills read
  ```json
  [{"id": "m01", "title": "...", "start": 0.0, "end": 0.0, "type": "hook",
    "quote": "...", "facts": ["F1"], "use": ["short", "linkedin", "thumbnail"], "score": 5}]
  ```
- `moments.md`: the same list as a table, ranked, for the human

Optional fields the video skills read: `"hook"` (on-screen text for a Short,
`*stars*` mark the highlighted words, defaults to `title`), `"skip": [[s, e]]`
(setup sentences to drop inside the moment), and `"slug"` (stable file names).
Short file numbers follow the order in `moments.json`, so put the hook first.

If the transcript misspells names or terms, write `replace.json` at the
campaign root (`{"Wrong": "Right"}`). Every skill that renders transcript text
as captions applies it.

Score 1 to 5 on: stands alone without context, specific (a number, a name, a
screen), and useful to the reader's job. Keep 8 to 15 moments. A 30 minute talk
usually has 6 Short-worthy moments, no more.

Shorts need 20 to 90 seconds of one speaker talking without "as I said earlier".
Trim start and end to full sentences.

### 5. Chapters and questions

- `chapters.md`: one `M:SS Title` line per section, in source-recording times,
  named as a step or question a viewer would search for
  (`12:19 Step 2: Run and log the answers`). `repurpose-longform` re-times
  these to the edited cut.
- Any question asked in chat or Q&A goes in `questions.md`, without the asker's
  name, with your note on whether the call answered it fully. Half-answered
  questions are next-video and next-post ideas.

## Output

```
<campaign>/
  source.json  transcript.json  transcript.txt  range.json
  facts.md  moments.json  moments.md  chapters.md  questions.md
```

Finish by showing the user the top 5 moments and any UNVERIFIED facts. Ask
them to confirm the range, the consent decision and the slug before any
build skill runs.

## Rules

- Quotes are verbatim from the transcript, fixed only for filler words
  (um, uh, like), false starts and stutters ("the, the"). Never improve what someone said.
- No em dashes. None of: seamless, powerful, cutting-edge, unlock, supercharge,
  leverage, AI-powered, revolutionize.
- This skill never writes public copy. Titles here are working titles.
