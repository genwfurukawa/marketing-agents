---
name: repurpose-email
description: "Use when turning a recorded call into email. Triggers on: 'newsletter from this call', 'recap email for attendees', 'follow-up email after the webinar', 'nurture sequence from the talk', 'email the people who registered', or as the email step of /repurpose. Reads a campaign folder from repurpose-capture and drafts a newsletter section or full issue, an attendee recap (with a separate version for no-shows), and a short nurture sequence for people who download the resource. Hands writing to email-agent. Drafts only; nothing is sent."
metadata:
  version: 1.0.0
---

# Repurpose: Email

Stage: BUILD · Level: L2 · Loop: sm-demand

Settings: read `brain/REPURPOSE.md` and the campaign's call-type preset (`templates/repurpose/presets/`) before asking anything. The preset sets the default assets and the consent rule; the settings file sets counts, links, brand and where drafts go.

Email is where the call reaches people who already raised a hand. Every email
has one idea and one ask.

## Before starting

Needs `moments.json`, `facts.md`, `chapters.md` and `questions.md` from
`repurpose-capture`. Load `brain/BRAND.md` and `brain/ICP.md`. Ask:

1. Which emails? (default: newsletter section + attendee recap)
2. The links that exist: recording or replay, long-form video, resource page,
   next event. Never invent a link; leave `[LINK: replay]` placeholders.
3. The one next step for this audience (book a call, register for the next
   session, download the resource).

## The emails

| Email | Audience | Shape | Length |
|---|---|---|---|
| Attendee recap | People who attended | Thanks, the 3 things covered (from `chapters.md`), the replay and resource, the one next step | Under 200 words |
| No-show recap | Registered, did not attend | The single finding (the `hook` moment), the replay, the next step | Under 120 words |
| Newsletter section | Subscribers | The finding, how it was found, one thing to do this week, link to the full piece | 150 to 300 words |
| Full newsletter issue | Subscribers | The section above as the lead, plus one `question` moment answered in full | 400 to 700 words |
| Nurture sequence | Resource downloaders | One email per `step` moment, 3 to 5 emails, 2 days apart, last one makes the ask | Under 180 words each |

## Steps

1. **Map moments to emails.** Propose which moment leads each email. Confirm
   with the user.
2. **Draft with `email-agent` (`.claude/agents/email-agent.md`).** Pass the moment, the quote, the fact IDs and
   the links. For each email write 3 subject lines (a specific one, a number from
   `facts.md`, and a plain statement of the finding; a question only if
   `brain/BRAND.md` allows question hooks) and preview text.
3. **Half-answered questions.** If `questions.md` has one, the newsletter is a
   good place to answer it fully. Ask the user for the full answer; do not
   make one up from general knowledge.
4. **Platform.** If the user's newsletter tool is connected (beehiiv,
   ConvertKit, Mailchimp), offer to save the issue there as a draft. Never
   schedule or send.

## Output

```
<campaign>/email/
  recap-attendees.md   recap-no-shows.md   newsletter-section.md
  newsletter-issue.md   nurture/01..05.md
```

Each file starts with: audience, subject lines, preview text, moment ID, fact
IDs, links used, status `DRAFT`. Stop here and hand off to the gates.

## Rules

- One link per email in the body, plus an optional P.S.
- The recap goes out within 48 hours of the call. Say so in the hand-off.
- No em dashes. None of: seamless, powerful, cutting-edge, unlock, supercharge,
  leverage, AI-powered, revolutionize.
