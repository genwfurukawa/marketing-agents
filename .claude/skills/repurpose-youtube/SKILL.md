---
name: repurpose-youtube
description: "Use when packaging a recorded call for YouTube. Triggers on: 'YouTube title for this recording', 'package the long-form', 'chapters and description for the video', 'thumbnail brief for the webinar', 'pinned comment', or as the YouTube step of /repurpose. Reads a campaign folder (moments, chapters, facts, and the rendered long-form and Shorts if present) and writes the title with alternates, thumbnail brief, description with chapters, pinned comment, tags, Shorts titles linking back to the main video, and a community post. Applies the packaging gate from youtube-packaging-first. Drafts only; nothing is uploaded."
metadata:
  version: 1.0.0
---

# Repurpose: YouTube packaging

Stage: BUILD · Level: L2 · Loop: sm-content

Settings: read `brain/REPURPOSE.md` and the campaign's call-type preset (`templates/repurpose/presets/`) before asking anything. The preset sets the default assets and the consent rule; the settings file sets counts, links, brand and where drafts go.

A recorded call becomes a video people search for when the title names the
job the viewer is trying to do. The call's best finding goes in the cold open
and the thumbnail, not necessarily the title.

## Before starting

Needs `moments.json`, `chapters.md`, `facts.md` from `repurpose-capture`.
Reads `video/longform.mp4` and `video/chapters.txt` from `repurpose-longform`
if they exist; chapter times must come from the cut, not the raw recording.
If the cut does not exist yet, write packaging with raw times and mark it
`CHAPTERS: RAW, re-time after the cut`.

## Steps

### 1. Title

Write 5 candidates in two families:
- **How-to** (searchable): "How to <do the job the call teaches>"
- **Finding** (clickable): the `hook` moment as a short claim

Pick one, with two alternates. Run the packaging gate from
`youtube-packaging-first`: the title and thumbnail together must make one
promise the first 30 seconds of the video keeps. Under 60 characters.

### 2. Thumbnail brief

Write `youtube/thumbnail-brief.md`: 3 concepts, each with the 2 to 4 word text,
the face expression or frame to use (a real frame from the recording or the
speaker's approved headshot, never a generated face), and the one visual
contrast. If the user wants images, hand to `youtube-thumbnail-agent`.

### 3. Description

- First 2 lines: what the viewer will learn, and the resource link.
- One paragraph with the finding, using numbers from `facts.md` only.
- Chapters from `video/chapters.txt` (first chapter at 0:00, at least 3, each
  10 seconds or longer).
- A "how this was measured" line when the video quotes data.
- One call to action.

### 4. The rest

- **Pinned comment:** 3 checks a viewer can do in 10 minutes, then the resource.
- **Tags:** 8 to 12, the how-to phrase first.
- **Shorts:** for each file in `video/shorts/`, a title under 60 characters and
  a description that links to the main video. Order: the hook Short first.
- **Community post:** the `hook` stat in two sentences plus the video link,
  with a frame or stat card as the image.

## Output

```
<campaign>/youtube/
  packaging.md   thumbnail-brief.md   description.txt
  pinned-comment.txt   shorts-titles.md   community-post.md
```

Stop here and hand off to the gates. Upload is the user's step.

## Rules

- Numbers only from `facts.md`. The description is public copy and goes
  through the same gates as a blog post.
- No em dashes. None of: seamless, powerful, cutting-edge, unlock, supercharge,
  leverage, AI-powered, revolutionize.
