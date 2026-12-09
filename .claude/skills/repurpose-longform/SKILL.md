---
name: repurpose-longform
description: "Use when turning a recorded call, webinar or talk into a publishable long-form video. Triggers on: 'cut the recording', 'edit the webinar for YouTube', 'make the long-form cut', 'remove the retakes and pauses', 'trim this to the talk', 'add an end card', 'write the chapters', or as the long-form step of /repurpose. Reads a campaign folder from repurpose-capture, trims to the talk range, removes retakes, false starts and long pauses, denoises, normalizes to -14 LUFS, appends an optional end card, and writes YouTube chapters. Renders real media with ffmpeg and whisper.cpp. For vertical clips, see repurpose-shorts. For the audio episode, see repurpose-podcast."
metadata:
  version: 1.0.0
---

# Repurpose: Long-form

Stage: BUILD · Level: L2 · Loop: sm-content

Settings: read `brain/REPURPOSE.md` and the campaign's call-type preset (`templates/repurpose/presets/`) before asking anything. The preset sets the default assets and the consent rule; the settings file sets counts, links, brand and where drafts go.

One recording in, one cut out: `<campaign>/video/longform.mp4`, `chapters.txt` and,
if asked, `end-card.png`. The transcript decides what gets said. The audio decides
where to cut: every edge is snapped to a measured silence or the quietest 20 ms frame,
never to a raw transcript timestamp.

L2 means the agent proposes every cut and a person approves the cut list before the
final render. Nothing here uploads anything.

## Input

A campaign folder written by `repurpose-capture`:

| File | Used for |
|---|---|
| `source/` or `source/source.json` | the video (required) |
| `transcript.json` | reading the talk; the fallback for word timings |
| `range.json` | `talk_start`, `talk_end`, `exclude` (cut entirely) |
| `brain/BRAND.md` (repo or any parent) | end-card colors, fonts and text |

## Requirements

- **ffmpeg** and **ffprobe**. macOS: `brew install ffmpeg` (here: `/opt/homebrew/bin/ffmpeg`).
- **whisper.cpp** (`whisper-cli`). macOS: `brew install whisper-cpp` (here: `/opt/homebrew/bin/whisper-cli`).
  Homebrew installs no usable model (`/opt/homebrew/share/whisper-cpp` only holds a
  test model, which is skipped). The scripts search, in order: `--model`,
  `$WHISPER_MODEL`, `~/.cache/whisper-models`, `~/.cache/whisper.cpp`,
  `~/.cache/hyperframes/whisper/models`, `~/.local/share/whisper.cpp/models`,
  `~/whisper.cpp/models`, `/opt/homebrew/share/whisper-cpp`, `./models`, and pick
  `medium.en` first, then `large-v3-turbo`, `small.en`, `base.en`. To get one:
  `curl -L -o ~/.cache/whisper-models/ggml-medium.en.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-medium.en.bin`
- **No model found:** word timings fall back to the transcript's cue timings (each
  cue's span split across its words by length). Pause removal still works, because
  it reads the audio. Retake and false-start edges are coarser, and the coverage
  check in `cuts.md` is approximate. The script says so when it happens.
- **Chrome or Chromium** for the end card only (set `CHROME=/path` if it is not in
  a standard place). Homebrew's ffmpeg ships without libass and drawtext, so text
  is rendered as HTML.
- Python 3.9+, standard library only. Set `PATH=/opt/homebrew/bin:$PATH` if Homebrew
  is not on the default PATH.

## Commands

```bash
L=.claude/skills/repurpose-longform/scripts/longform.py
C=campaigns/2026-12-03-named-not-cited          # the campaign folder

python3 $L words    $C --vocab "Names, Products"  # word-level transcript of the talk range
python3 $L plan     $C                           # keep list, cuts.md, coverage check
python3 $L endcard  $C --title "Get the *checklist*" --text "Link in the description." --url example.com
python3 $L render   $C --end-card --denoise      # video/longform.mp4 at -14 LUFS
python3 $L chapters $C                           # video/chapters.txt
python3 $L levels   $C --at 642.6                # 20 ms energy frames around a source time
```

Every command takes `--slice A B` (source seconds or M:SS) where it matters, for a
fast test on a few minutes before the full run.

## Steps

### 1. Words

`words` runs whisper on the talk range only. The audio is split at pauses into chunks
of 6 seconds or less, every chunk goes through one whisper run, and each chunk's words
are rescaled into its measured speech span. Whisper over one long file drifts by
seconds; per chunk it stays within about 0.1 s. A 36-minute talk takes about 7 minutes
with `medium.en` on an M2 Pro.

`--vocab` is the whisper prompt. Put in only names that are actually said. Whisper
sometimes copies prompt words into a quiet chunk, so a long list does more harm
than good. Read `video/build/words.txt` for prompt words that show up out of place.

### 2. Decide what to cut (the judgment step)

Read `video/build/words.txt` end to end. Each line is a speech chunk with its
timestamp and the id of its first word. Write `video/build/removals.json`:

```json
[
  {"from": "w112", "to": "w140", "reason": "retake"},
  {"from": "w301", "to": "w305", "reason": "false start"},
  {"start": "19:00", "end": "19:17", "reason": "searching for a tab"}
]
```

- **Retakes:** the same sentence said twice or more. Keep the last complete take.
- **False starts:** "So in this, in this session" loses "So in this".
- **Dead air with sound:** hunting for a window, "can you see my screen", a tangent
  the user asked to drop. Use `start`/`end` times for these.
- **Leave in** tangents, jokes, rhetorical repeats and anything that changes a claim.
  List ambiguous spans for the user instead of cutting them.

`range.json` handles the waiting room, the Q&A and other `exclude` spans. Do not
repeat them here.

### 3. Plan and approval gate

`plan` writes `video/build/keep.json`, `cuts.md` and `transcript.cut.json` (kept
words on the cut timeline, for captions). Pauses over `--max-pause` (0.45 s) shrink
to `--keep-pause` (0.25 s). For screen shares where the speaker waits for the screen,
use `--max-pause 0.8 --keep-pause 0.5`.

`cuts.md` ends with a coverage check: `N kept words clipped, N removed words leaking
through`. Widen or narrow a removal by one word until it reads 0 and 0, or explain the
one that remains (a word whisper timed late is common; check it with `levels`).

Show the user the summary: old and new length, removals by reason, every removed
phrase, and anything left in on purpose. **Wait for approval before the final render.**

### 4. Render

```bash
python3 $L render $C --end-card --denoise
```

Each keep segment is encoded on its own with 12 ms audio fades at the joins, then the
segments are joined and the audio gets a two-pass linear loudnorm to -14 LUFS,
-1.5 dBTP (YouTube and LinkedIn). Expect -14 plus or minus 0.5. A 3-minute slice takes
about 30 seconds. `--height 1080` rescales; the default keeps the source size.
`--crop X:Y:W:H` keeps only part of the frame (a screen share without the browser bar).

`--denoise` applies ffmpeg's `afftdn`. For a bad room, suggest a dedicated speech
enhancer as a manual step and say it is manual.

### 5. End card (optional)

Text comes from flags, else from a `## Video` section in `brain/BRAND.md`:

```markdown
## Video
background: #101010
ink: #ffffff
highlight: #ffd60a
highlight_ink: #101010
font_file: brand/fonts/YourFont.woff2
name_line: Your Name · Your Company
url: example.com/resources
end_card_title: Get the *checklist*
end_card_text: The template from this video is linked in the description.
```

`*stars*` mark the highlighted words. With no brand file and no flags, the card is
neutral dark gray with a yellow highlight; tell the user it is a placeholder look.
The end card never makes a claim the talk did not make, and it names a resource only
if the resource exists.

### 6. Chapters

If repurpose-capture wrote `<campaign>/chapters.md` (one `M:SS Title` line per section,
source times), `chapters` reads it directly. Otherwise, or to override it, read
`transcript.txt` (source times) and write `video/build/chapters.src.json`:

```json
[{"at": "2:57", "title": "Why buyers start in AI search"},
 {"at": "10:42", "title": "The audit results"}]
```

Chapter on shifts in subject, 5 to 15 for a 30 to 40 minute talk. Titles are what
the viewer learns there, 40 characters or fewer. `chapters` maps each source time
onto the cut, forces the first to 0:00, drops any under 10 seconds apart, and warns
under 3 (YouTube's minimums).

### 7. Check and hand off

- `ffprobe` the output: duration, 25/30 fps, audio 48 kHz.
- Pull a frame on each side of three cuts and from the end card, and read them. A jump
  cut on a face is normal. On a screen share, a vanished dialog or a teleporting cursor
  confuses the viewer, so list those.
- You cannot judge pacing by ear. Hand `longform.mp4` to the user and ask for
  timestamped notes, then edit `removals.json`, re-plan and re-render.
- Before upload, the user scrubs the screen share for anything private (tabs, inbox,
  other clients). Say this every time.

## Gates

`longform.mp4` is a draft until a person watches it. Chapters and end-card text go
through `gates/` like any other copy: no em dashes, no banned words, every claim
traceable to `facts.md`.

## Known limits

- One video source. Multi-cam or separately recorded audio must be synced first.
- No zooms, lower thirds or animated captions. Hand those to a motion tool.
- Whisper cannot tell two complete takes apart on delivery. Ask the user.
