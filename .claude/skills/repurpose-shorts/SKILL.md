---
name: repurpose-shorts
description: "Use when cutting vertical clips from a recorded call, webinar or talk. Triggers on: 'make Shorts from this', 'cut vertical clips', 'clips for YouTube Shorts and LinkedIn', 'turn the moments into Shorts', 'burn in captions', or as the Shorts step of /repurpose. Reads the moment map from repurpose-capture and renders one 1080x1920 mp4 per chosen moment, with a hook title and burned-in, word-synced captions, at -14 LUFS, plus a shorts.md with each Short's title, description and the timestamp it came from. Renders real media with ffmpeg, whisper.cpp and headless Chrome. For the full-length cut, see repurpose-longform."
metadata:
  version: 1.0.0
---

# Repurpose: Shorts

Stage: BUILD · Level: L2 · Loop: sm-content

Settings: read `brain/REPURPOSE.md` and the campaign's call-type preset (`templates/repurpose/presets/`) before asking anything. The preset sets the default assets and the consent rule; the settings file sets counts, links, brand and where drafts go.

Moments in, vertical clips out: `<campaign>/video/shorts/NN-slug.mp4` and
`<campaign>/video/shorts.md`. The agent picks moments and writes the copy. A person
approves the list of moments before rendering and watches every Short before it posts.

## Input

| File | Used for |
|---|---|
| `moments.json` | which ranges become Shorts: every moment whose `use` includes `"short"`, or `--ids` |
| `source/` | the video |
| `range.json` | `exclude` spans are cut out of a moment that crosses them |
| `facts.md` | the facts each moment cites, copied into `shorts.md` with their source lines |
| `replace.json` (optional) | caption spelling fixes, `{"Wrong": "Right"}` |
| `brain/BRAND.md` (optional) | colors, fonts, name line, url (see repurpose-longform for the format) |

Two optional moment fields the script reads if present: `"hook"` (on-screen headline,
`*stars*` mark the highlight; defaults to `title`) and `"skip": [[s, e], ...]` (setup
sentences to drop inside the moment).

## Requirements

- **ffmpeg** and **ffprobe** (here: `/opt/homebrew/bin/ffmpeg`).
- **whisper.cpp** `whisper-cli` (here: `/opt/homebrew/bin/whisper-cli`) and a ggml model.
  The model search order and download command are in repurpose-longform's SKILL.md.
  Each Short is transcribed fresh from its own audio, so captions land on the word.
- **No model:** captions fall back to transcript cue timings split by word length. The
  highlighted word then drifts by up to a second inside each cue. The script prints a
  warning and `shorts.md` records the caption timing used, so say it in the hand-off.
- **Chrome or Chromium** (headless) renders the hook, captions and name line. Homebrew's
  ffmpeg has no libass or drawtext. Set `CHROME=/path` if it is somewhere unusual.
- Python 3.9+, standard library only. `scripts/shorts.py` imports
  `../repurpose-longform/scripts/media.py`, so keep the two skills together.

## Commands

```bash
S=.claude/skills/repurpose-shorts/scripts/shorts.py
C=campaigns/2026-12-03-named-not-cited

python3 $S render $C --ids m01,m04 \
  --crop 20:116:1693:952 --cam 1640:0:260:146 --mask 1598:116:115:70 \
  --vocab "Names, Products" --fix "Hubspot=HubSpot"
python3 $S preview $C --at 6        # one still per Short, to check the layout
```

| Flag | What it does |
|---|---|
| `--layout split` (default) | hook on top, the source in a frame, captions under it, optional facecam under that. For screen shares and slides. |
| `--layout full` | the source cropped to fill 9:16, hook band on top, captions over the lower third. For talking heads. |
| `--crop X:Y:W:H` | the source region to show (slide area of a screen share) |
| `--cam X:Y:W:H` | the facecam region of the source, shown under the captions |
| `--mask X:Y:W:H` | paint over part of the source (a facecam tile that overlaps the slide) |
| `--max-pause 0.5` / `--no-tighten` | pauses longer than this shrink to 0.25 s; or keep them |
| `--denoise` | ffmpeg `afftdn` |
| `--background --ink --highlight ...` | brand overrides; flags beat `brain/BRAND.md` |
| `--rewrite-md` | replace an existing `shorts.md` (otherwise a fresh draft goes to `video/build/shorts.draft.md`) |

Find crop rectangles by pulling a frame (`ffmpeg -ss 300 -i <video> -frames:v 1 f.png`)
and reading it. Zoom puts the active speaker tile top right of a shared screen.

## Steps

### 1. Choose the moments

Read `moments.json` and show the user the candidates tagged `short`: title, length,
type, and the quote. Good Shorts:

- Open on the claim, the number or the question. No "so, as I was saying".
- Stand alone. No "like I showed earlier".
- Run 30 to 90 seconds. Over 90, look for a `skip` span or a tighter range.
- Carry one idea. Two ideas make two Shorts.

Confirm the list before rendering. Adjust `start`/`end` in `moments.json` if a moment
starts mid-sentence; read `transcript.txt` around the edges.

### 2. Render

Each Short: the moment range minus `exclude` and `skip` spans, leading and trailing
silence trimmed, long pauses shrunk, frame-accurate trims with 12 ms fades, captions
in phrases of up to 4 words with the spoken word highlighted, two-pass loudnorm to
-14 LUFS. About 35 seconds per minute of Short on an M2 Pro.

### 3. Check every Short

- `ffprobe`: 1080x1920, 25 or 30 fps, audio present, duration as expected.
- `preview` stills at 3 points per Short. Read them: hook not clipped, captions clear of
  the frame, the facecam tile not doubled, nothing private on screen.
- Read the "What is said" block in `shorts.md` for caption misspellings (product and
  people names). Add fixes to `replace.json` and render again.

### 4. Write `shorts.md`

The script writes a draft per Short: file, source timestamp, caption timing, title,
a description built from the moment's facts, the facts with their sources, and the
words said. Rewrite title and description by hand:

- **Title:** 60 characters or fewer, states the finding, no clickbait.
- **Description:** 1 or 2 sentences that add context the clip lacks (when, how measured),
  then the call to action from the campaign. Every number traces to a fact in
  `facts.md`. Scope stays honest: "one run", "in this test", when the fact says so.
- Keep the "From" line. It is how anyone finds the moment in the source later.
- Run the copy through `gates/`: no em dashes, no banned words, the reader as subject.

## Known limits

- Captions are one style (phrase with highlighted word). For animated captions or
  zooms, hand the clip to a motion tool.
- Whisper misspells names it has not heard. `--vocab` and `replace.json` fix most of it;
  read the words block every time.
- Other speakers' faces and words go public only with their consent, per repurpose-capture.
