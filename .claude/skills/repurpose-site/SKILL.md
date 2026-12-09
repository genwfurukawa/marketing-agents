---
name: repurpose-site
description: "Use when turning a recorded call into website content. Triggers on: 'blog post from this call', 'turn the recording into a blog', 'AEO page from this webinar', 'FAQ from the Q&A', 'glossary pages from the talk', or as a site step of /repurpose. Reads a campaign folder from repurpose-capture and drafts a first-person blog post with real frames from the video, an AEO answer page, an FAQ block from attendee questions, and optional glossary pages. Hands writing to blog-writer and aeo-page-generator. Drafts only; nothing is published."
metadata:
  version: 1.0.0
---

# Repurpose: Site

Stage: BUILD · Level: L2 · Loop: sm-content

Settings: read `brain/REPURPOSE.md` and the campaign's call-type preset (`templates/repurpose/presets/`) before asking anything. The preset sets the default assets and the consent rule; the settings file sets counts, links, brand and where drafts go.

The call is the evidence. The site assets are the version a buyer or an AI
engine can find later. Each asset answers one question a buyer would type.

## Before starting

Needs a campaign folder from `repurpose-capture` (`transcript.txt`,
`moments.json`, `facts.md`, `chapters.md`, `questions.md`). If it is missing,
run `repurpose-capture` first. Load `brain/CONTEXT.md`, `brain/BRAND.md`,
`brain/ICP.md`. If they do not exist, say so and build them before drafting.

Ask the user which of these they want (default: blog + AEO page + FAQ):

| Asset | Built with | Output |
|---|---|---|
| Blog post, first person | `blog-writer` | `site/blog/index.md` + `site/media/` |
| AEO answer page | `aeo-page-generator` (type: usually `what-is`, `buyer-guide` or `problem-solution`) | `site/aeo/` |
| FAQ block with schema | `schema-generator` (FAQPage) | `site/faq.md` + `site/faq.jsonld` |
| Glossary pages | `aeo-page-generator` (type: `glossary`), one per `definition` moment | `site/glossary/<term>.md` |
| Teardown page | `cited-page-teardown` on any page the call examined live | `site/teardown/` |

## Steps

### 1. Pick the question

From `moments.md` and `chapters.md`, write the one buyer question the blog
answers and the one the AEO page answers. They should differ: the blog is the
story of what happened on the call; the AEO page is the reusable answer.
Confirm both with the user in one message.

### 2. Grab frames

Every `demo` moment gets a real frame from the recording. No stock images, no
generated screenshots.

```bash
python3 .claude/skills/repurpose-site/scripts/grab_frames.py <campaign> --from-moments demo,stat
python3 .claude/skills/repurpose-site/scripts/grab_frames.py <campaign> --times 18:14,20:33
```

Look at each frame. Drop any that show a private tab, an email, a customer
name the user has not cleared, or a half-loaded page.

### 3. Draft the blog post

Run `blog-writer` with the call as the interview: the transcript replaces the
interview step. Pass it the chosen question, the ranked moments, the frames
and `facts.md`. Structure that works for a recorded talk:

1. The finding, in the first two sentences
2. How it was found (the method, briefly)
3. One section per `step` or `demo` moment, with its frame
4. What to do this week (the reader's action)
5. The resource and, if one exists, the video embed

Every number cites a fact ID in a comment (`<!-- F3 -->`) so the gate can
check it. Mark gaps `[NEEDS SOURCE]`; do not fill them.

### 4. Draft the AEO page

Run `aeo-page-generator` with the chosen page type and the call as the source
of facts. The answer goes in the first paragraph. Headings are buyer questions.
It auto-chains `aeo-checker`, `aeo-injector` and `voice-validator`.

### 5. FAQ from questions

Each entry in `questions.md` that the call answered becomes a Q&A pair: the
question in the buyer's words (no asker name), the answer from the transcript,
fact IDs attached. Half-answered questions go to the user as content ideas, not
into the FAQ. Generate FAQPage JSON-LD with `schema-generator`.

## Output

```
<campaign>/site/
  blog/index.md   media/*.jpg   aeo/   faq.md   faq.jsonld   glossary/
```

Stop here. Hand off to the gates (see `repurpose`, step 4). Nothing is
published by this skill.

## Rules

- First person for the blog, from the speaker's side. The subject of every
  sentence is the reader or their business, never the tool.
- Other people on the call are never named without consent recorded in
  `range.json` notes.
- No em dashes. None of: seamless, powerful, cutting-edge, unlock, supercharge,
  leverage, AI-powered, revolutionize.
