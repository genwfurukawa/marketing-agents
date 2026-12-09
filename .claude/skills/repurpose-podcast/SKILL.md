---
name: repurpose-podcast
description: "Use when turning a recorded call, webinar or talk into a podcast episode. Triggers on: 'make a podcast episode from this', 'export the audio for Spotify', 'podcast version of the webinar', 'write the episode notes', 'podcast title and timestamps', or as the podcast step of /repurpose. Reads a campaign folder from repurpose-capture and writes a trimmed, loudness-normalized episode.mp3 plus podcast.md: 3 title options, a description, timestamps and 3 takeaways, each claim traced to facts.md. Renders real audio with ffmpeg. For the video cut, see repurpose-longform. For a standalone podcast transcript with no campaign folder, see /process-podcast."
metadata:
  version: 1.0.0
---

# Repurpose: Podcast

Stage: BUILD · Level: L2 · Loop: sm-content

Settings: read `brain/REPURPOSE.md` and the campaign's call-type preset (`templates/repurpose/presets/`) before asking anything. The preset sets the default assets and the consent rule; the settings file sets counts, links, brand and where drafts go.

One recording in, one episode out: `<campaign>/audio/episode.mp3` and
`<campaign>/audio/podcast.md`. The script does the audio. The agent writes the
metadata from the episode-timed transcript. A person approves both before upload.

## Input

| File | Used for |
|---|---|
| `source/` | the audio track (preferred) or the video's audio |
| `range.json` | `talk_start`, `talk_end`, `exclude` |
| `transcript.json` | re-timed to the episode for timestamps |
| `facts.md` | every number in the description and takeaways |
| `moments.json` | the strongest claims, as a starting point for titles and takeaways |
| `video/build/keep.json` (optional) | with `--from-longform`, the episode uses the same edit as the video |
| `brain/BRAND.md` | voice for the copy, and the default call to action |

## Requirements

- **ffmpeg** with libmp3lame (Homebrew's build has it; here: `/opt/homebrew/bin/ffmpeg`).
- No whisper model is needed. Timestamps come from the transcript's cue times mapped
  onto the episode, which is accurate to the cue (a few seconds), fine for chapters.
- Python 3.9+, standard library only. `scripts/podcast.py` imports
  `../repurpose-longform/scripts/media.py`, so keep the two skills together.

## Commands

```bash
P=.claude/skills/repurpose-podcast/scripts/podcast.py
C=campaigns/2026-12-03-named-not-cited

python3 $P render $C --denoise --title "Working title" --artist "Show or host name"
python3 $P render $C --from-longform           # same cuts as video/longform.mp4
python3 $P tag $C                              # after podcast.md: ID3 title + chapters
```

| Flag | Default | What it does |
|---|---|---|
| `--lufs` | -16 | integrated loudness target, two-pass linear, -1.5 dBTP ceiling. -16 is the common podcast target; -14 matches the video |
| `--bitrate` / `--mono` | 128k stereo | use `--mono --bitrate 96k` for a voice-only show |
| `--max-pause` / `--keep-pause` | 1.0 / 0.5 | gentler than the video: listeners need a breath between thoughts |
| `--no-tighten` | off | keep every pause |
| `--denoise` | off | ffmpeg `afftdn` |
| `--slice A B` | | only this source range, for a quick test |

A 34-minute episode renders in about 3 minutes with `--denoise`.

## Steps

### 1. Render the audio

Run `render`. It writes `audio/episode.mp3`, `audio/build/keep.json` and
`audio/build/episode-transcript.txt`, and prints the measured loudness. Confirm with
`ffprobe audio/episode.mp3` (mp3, 44.1 kHz, the expected duration).

If the call has a Q&A the user wants kept, it must be outside `exclude` in
`range.json`, and every other speaker needs consent (see repurpose-capture).

### 2. Read before writing

Read `audio/build/episode-transcript.txt` end to end before drafting anything. The best
titles and takeaways only show once you have the whole arc. Then read `facts.md` and
`moments.json`.

### 3. Write `audio/podcast.md`

One file, these sections, in this order, with `##` headings:

**`## Title options`**: 3, numbered. Each teaches something specific and takes a
different angle (a how-to, a finding, a question). 70 characters or fewer, the outcome
first. With a guest, end with `| Guest Name, Role at Company`. Recommend one in a
line under the list.

**`## Description`**: For both YouTube and Spotify, plain text.
- A 1 to 2 sentence hook in the first 150 characters: what the listener walks away with.
- 3 to 5 sentences on what the episode covers, naming the specific frameworks, numbers
  and examples discussed. No "in this episode we discuss" preamble.
- One call to action, from `brain/BRAND.md` or the user. Never invent a URL.
- Under 4,000 characters in total, timestamps included.

**`## Timestamps`**: One line per subject shift, `M:SS Title` (or `H:MM:SS` past an hour),
from the bracketed times in `episode-transcript.txt`. The first line is `0:00`. Aim for
5 to 10 on a 30 to 60 minute episode. Chapter on shifts, not every 5 minutes. Titles are
short and say what the listener learns there.

**`## Takeaways`**: 3, numbered. Each a complete, usable point from what was actually
said, not a topic. Lead with the specific claim or number. Add `(F3)` after any number
so the fact is traceable.

**`## Sources`**: every fact ID used, copied from `facts.md` with its source line. This
section stays in the file and is not pasted into the episode notes.

**`## Learn more`** (optional): tools, pages and people named in the episode, with links
only where the link is known.

### 4. Tag the mp3

`python3 $P tag $C` writes the first title option and the timestamps into the mp3 as
ID3 title and chapter frames, so podcast apps that read chapters show them.

### 5. Gate and hand off

Run `podcast.md` through `gates/` (a different model family from the writer): voice from
`brain/BRAND.md`, no em dashes, none of the banned words, every number matched to
`facts.md`, scope caveats kept ("one run", "a test on one company"). Then report:
the recommended title and why in one sentence, episode length and loudness, and the
file paths. Do not paste the whole file into chat.

## Known limits

- One audio source. Separate tracks per speaker must be mixed first.
- No intro or outro music. Add it in an editor, or prepend with ffmpeg's concat and say so.
- Timestamps are cue-accurate, not word-accurate. Fine for chapters, not for clipping.
