---
name: repurpose-social
description: "Use when turning a recorded call into social posts. Triggers on: 'LinkedIn posts from this call', 'carousel from the recording', 'stat cards from the webinar', 'thread from this talk', 'captions for the Shorts', or as the social step of /repurpose. Reads a campaign folder from repurpose-capture and drafts a LinkedIn post series (anchor, carousel, lesson), a carousel, single-stat image cards, an X or Threads thread, and per-platform captions for any rendered Shorts, plus a posting calendar. Hands writing to linkedin-post-writer and carousel-agent. Drafts only; nothing is posted."
metadata:
  version: 1.0.0
---

# Repurpose: Social

Stage: BUILD · Level: L2 · Loop: sm-social

Settings: read `brain/REPURPOSE.md` and the campaign's call-type preset (`templates/repurpose/presets/`) before asking anything. The preset sets the default assets and the consent rule; the settings file sets counts, links, brand and where drafts go.

One call usually holds three LinkedIn posts, not ten. Each post carries one
moment and one ask. The series works because each post points at the same
resource and the same long-form video.

## Before starting

Needs `moments.json`, `facts.md` and `transcript.txt` from `repurpose-capture`.
Load `brain/BRAND.md` and `brain/ICP.md`. Check whether `video/shorts.md` and
`video/longform.mp4` exist; if they do, the posts link to them.

Ask the user for the one resource every post points to (a guide, a template, a
checklist page) and its URL, or confirm there is none.

## The series

| # | Post | Moment type | Format | Built with |
|---|---|---|---|---|
| 1 | Anchor | `hook` | Text + one image (stat card or frame) | `linkedin-post-writer` |
| 2 | How it works | `step` x 5 to 8 | Carousel (document post) | `carousel-agent` (`.claude/agents/carousel-agent.md`) |
| 3 | Lesson | `story` or `question` | Text, optionally with a Short | `linkedin-post-writer` |

Extra formats, when the user asks:

| Asset | From | Notes |
|---|---|---|
| Stat cards | each `stat` moment | One number per image, 1080x1350. Number, one line of context, source line in small type. |
| X / Threads thread | `step` moments in order | One step per post, Short or frame attached to each. First post is the hook. |
| Shorts captions | `video/shorts.md` | One caption per platform: LinkedIn (2 to 3 lines, no hashtags in body), YouTube (title + #shorts tags), Instagram and TikTok (hook line + 3 to 5 tags). |
| Community answers | `question` moments | Hand to `community-seeding`. Answer the thread's question first; link only where the community allows it. |

## Steps

1. **Pick moments.** Propose which moment carries each post, with the quote and
   fact IDs. Confirm with the user in one message.
2. **Draft.** Run `linkedin-post-writer` for posts 1 and 3 with the moment as
   the Insight Object. Run `carousel-agent` for post 2. Rules for all of them:
   - The hook is what the speaker found or did, plus the exact question it
     answers. Not a teaser.
   - Numbers only from `facts.md`, with the fact ID in a comment.
   - Links go in the first comment, never the post body. Write the first comment.
3. **Render visuals.** Stat cards and carousel slides are built as HTML using
   the brand colors and fonts in `brain/BRAND.md`, then exported to PNG or PDF.
   A real frame from the recording beats any illustration; use
   `repurpose-site/scripts/grab_frames.py` to get one.
4. **Calendar.** Write `social/calendar.md`: two weeks, one post per weekday at
   most, Shorts spaced every one or two days after the long-form goes live.
   The anchor post goes out the same day as the video or blog post.

## Output

```
<campaign>/social/
  01-anchor.md   02-carousel.md   carousel.pdf   03-lesson.md
  stat-cards/*.png   thread.md   shorts-captions.md   calendar.md
```

Each post file has a header: moment ID, fact IDs, resource link, status
`DRAFT`. Stop here and hand off to the gates.

## Rules

- No engagement bait ("comment YES"), no "not X, it's Y" framing, no
  hashtag walls in LinkedIn post bodies.
- Other people on the call are never named or quoted without consent noted in
  `range.json`.
- No em dashes. None of: seamless, powerful, cutting-edge, unlock, supercharge,
  leverage, AI-powered, revolutionize.
