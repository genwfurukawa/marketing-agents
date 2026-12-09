# REPURPOSE.md

Your settings for the `repurpose` skills. Copy this file to `brain/REPURPOSE.md`
and fill it in once, or run `/repurpose` and answer its setup questions; it
writes this file for you. Every `repurpose-*` skill reads it before asking you
anything, and only asks about what is blank here.

Leave a line empty rather than guessing. Delete sections you will never use.

## Defaults

- **Default call type:** <!-- webinar | sales-call | podcast | customer-interview | demo. Presets live in templates/repurpose/presets/ -->
- **Campaign folder:** campaigns/
- **Language:** English
- **The one link every asset points to:** <!-- a resource page, a signup, a booking page -->
- **The one next step for the audience:** <!-- "book a call", "join the newsletter", "register for the next session" -->

## Consent

- **Other speakers by default:** <!-- unnamed: questions paraphrased, never named or quoted | named-with-consent | excluded -->
- **Who has agreed to be named:** <!-- list names, or leave empty -->

## Channels

Tick what you use. The number is how many of each the skills make per call.

| Channel | Use | How many | Where drafts go |
|---|---|---|---|
| YouTube long-form | [ ] | 1 | |
| YouTube Shorts | [ ] | 6 | |
| Instagram Reels / TikTok | [ ] | same as Shorts | |
| LinkedIn posts | [ ] | 3 | <!-- e.g. Postiz, Buffer, or files only --> |
| LinkedIn carousel | [ ] | 1 | |
| X / Threads | [ ] | 1 thread | |
| Blog post | [ ] | 1 | <!-- e.g. WordPress, Webflow, a repo --> |
| AEO answer page | [ ] | 1 | |
| Newsletter | [ ] | 1 section | <!-- e.g. beehiiv, ConvertKit, Mailchimp --> |
| Attendee recap email | [ ] | 1 | |
| Nurture sequence | [ ] | 3 to 5 | |
| Podcast episode | [ ] | 1 | <!-- host --> |

## Video look

Read by repurpose-longform, repurpose-shorts and repurpose-podcast.

- **Background:** #
- **Text (ink):** #
- **Highlight:** #
- **Accent:** #
- **Display font:**
- **Body font:**
- **Name line on the end card:** <!-- "Your Name · Your Company" -->
- **End card text:**
- **Caption style:** <!-- word-by-word highlight | full sentence -->
- **Speaker crop:** <!-- e.g. Zoom gallery: crop x:y:w:h, mask the self-view tile -->

## Words

- **Spelling fixes for captions:** <!-- "Wrong" -> "Right", one per line. Goes to replace.json. -->
- **Names and terms Whisper should know:** <!-- only names actually said on your calls -->

## My own asset types

Add any asset the skills don't make yet. Each one points at a recipe file in
`templates/repurpose/recipes/` with its structure, length and rules.

| Asset | Recipe file | From which moment type |
|---|---|---|
| | | |
