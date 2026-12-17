---
name: offsite-placements
description: "Find the third-party pages AI answers cite for a client's buyer questions, decide which ones the client can get onto (listings, directories, review sites, roundups, community threads), and draft the submission or pitch for each, tracked in one placements log. Triggers on: 'get us listed', 'directory submissions', 'where should we be listed', 'pitch the cited sources', 'off-site for [client]', 'who does ChatGPT cite instead of us'. Drafts only: a person sends every submission and pitch."
metadata:
  version: 1.0.0
---

# Off-site Placements

AI answers name companies that appear on the pages they cite. This skill turns the list of
cited pages into a monthly set of placements: target, the ask, the drafted text, and its state.

Read the client's `config/voice-guide.md` before writing any text a person will read (pages, notes,
pitches, profiles, copy). It wins over every other style note in this file.

## Inputs

1. The client config (`brand`, `query_audit.competitors`), `brain/truth.md`, `config/voice-guide.md`.
2. Cited sources from the newest tracking rounds: `cited-sources.json` (per domain: answers citing it,
   prompts covered, URLs) when the measurement run has it; otherwise the citations inside the
   newest `research/aeo-scans/*/engine_map.json`. With neither, stop with a BLOCKED line asking for a tracking round.
3. The placements log, `intelligence/placements/log.csv`, so nothing is pitched twice.

## Classify each cited domain

Take every domain cited in 2+ answers across buying questions (not the brand question). Drop the
client's own domain. Put each in one class:

| Class | Example | The ask |
|---|---|---|
| directory | G2, Capterra, Product Hunt, category directories | a complete, matching profile |
| roundup | 'best X tools' or 'X alternatives' articles | inclusion, with a one-paragraph case |
| review | an analyst or blogger reviewing tools | a product walkthrough or trial |
| community | Reddit, forums, Q&A threads | a useful answer, disclosed, from the founder |
| competitor-owned | a competitor's own page | none; record it and skip |
| reference | Wikipedia, docs, standards bodies | none unless the client meets their notability rules |

For each, open the cited URL and record: who publishes it, whether competitors are on it, whether the
client is already there, how inclusion works (form, email, editor named on the page), and any fee.
Never guess a contact. No contact on the page means `contact: none found`.

## Pick

Rank by answers citing the domain times buyer prompts covered. Pick up to 10 a month, at most 5
directories. Skip any placement that needs payment over $0 unless the client approved paid listings
in config. Skip community threads older than 12 months or locked.

## Draft

One file per placement at `production/drafts/placements/{YYYY-MM}/{domain}.md`:

- **Target:** URL, class, why it matters (the prompts it is cited for, with the count).
- **Profile or pitch text** in the client's voice:
  - directory: name, one-liner exactly as in `brain/truth.md`, category, 50 and 150 word
    descriptions, pricing as public, 3 to 5 features, logo and screenshot needs.
  - roundup or review: a pitch under 120 words to the named editor. One reason the client belongs on
    this page, tied to the page's own criteria. One proof point from the Brain. No attachments promised
    that do not exist.
  - community: a direct answer to the thread's question first, the client mentioned once, with
    disclosure ('I run X').
- **Facts used**, each with its Brain source.

Every directory profile uses the same one-liner, category and pricing words, so AI reads one
consistent description.

## Log

Append one row per placement to `intelligence/placements/log.csv` with columns
`date,domain,url,class,prompts_cited,ask,contact,draft,state,live_url,checked_at`. State is one of
`drafted, sent, live, declined, skipped`. Only a person moves a row to `sent`. On each run, re-check
rows at `sent` for 30+ days: open the page and set `live` with the URL when the client appears.

## Hard rules

- Never submit a form, send an email or post a comment. Drafts and the log only.
- No review solicitation, fake accounts, or undisclosed posts. Community answers carry disclosure.
- Every claim matches `brain/truth.md` word for word where the truth file has it.
- Print a final plain-text line: PLACEMENTS: {client} {n} drafted, {live} live this run
