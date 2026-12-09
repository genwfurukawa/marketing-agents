# Preset: webinar, lesson or talk

For a session you led, where you are the main speaker and attendees mostly
listen. This is the default preset.

## Consent

- Attendees are never named or quoted. Their questions may appear as unnamed
  paraphrases ("one attendee asked...").
- Exclude the Q&A from video unless every speaker in it agreed.

## What capture looks for

All the standard types in `repurpose-capture`: `hook`, `stat`, `demo`,
`definition`, `step`, `question`, `story`.

## Default assets

| Asset | From | Built with |
|---|---|---|
| Long-form video | the talk range | `repurpose-longform` |
| 6 Shorts | top `hook`, `stat`, `definition` moments | `repurpose-shorts` |
| YouTube packaging | all | `repurpose-youtube` |
| Blog post with frames | `step` + `demo` | `repurpose-site` |
| AEO page + FAQ | the method + attendee questions | `repurpose-site` |
| LinkedIn series (3) + carousel | `hook`, `step`, `story` | `repurpose-social` |
| Attendee and no-show recaps | `chapters.md` | `repurpose-email` |
| Newsletter section | the `hook` | `repurpose-email` |
| Podcast episode | the talk range | `repurpose-podcast` |
