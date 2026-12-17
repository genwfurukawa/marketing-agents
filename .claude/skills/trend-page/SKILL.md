---
name: trend-page
description: "Turn a fresh news item in the client's category (a model release, a platform change, a competitor launch, new data) into a short page that answers what it means for the client's buyers, drafted within 24 hours of the news so it can be live inside 48. Triggers on: 'write a trend page', 'react to this news', 'what does [news] mean for our buyers', 'newsjack this', and picks from the daily news brief. Drafts for the gates; never publishes."
metadata:
  version: 1.0.0
---

# Trend Page

A trend page wins while the news is new and few pages answer the buyer's version of the
question. Speed matters, but a wrong fact costs more than a late page.

Read the client's `config/voice-guide.md` before writing any text a person will read (pages, notes,
pitches, profiles, copy). It wins over every other style note in this file.

## Pick (only when a story is not given)

Read the newest daily news brief for the client if you keep one (for example under
`intelligence/digests/`); otherwise search the last 48 hours for the client's category and competitors).
Keep a story only if all three hold:

1. It happened in the last 72 hours and has a primary source (the company's post, the filing, the
   docs page, the dataset). A story known only from secondary coverage is dropped.
2. It changes something the client's ICP decides, buys or does (`config/icp-psyche.md`).
3. The client has a real angle: product experience, data, or a position in `config.yaml`
   `positioning.contrarian_pov`.

Pick one. Name it and the two dropped, with the reason, in the draft's opening note.

## Write

`production/drafts/{YYYY-MM-DD}-trend-{slug}.md`, engine draft frontmatter
(`templates/engine/draft.md`), `format: reaction`, `channel: blog`, plus `news_source: {primary URL}`
and `news_date: {date}`.

Structure:

1. Title as the buyer's question ('What does X mean for Y?'), under 65 characters.
2. First 2 sentences: what happened, with the date and a link to the primary source, and the answer.
3. 'What changed', 3 to 5 facts, each linked to the primary source.
4. 'What it means for {ICP}', the client's angle, tied to a decision the reader makes this quarter.
5. 'What to do now', 3 concrete steps.
6. 'What we don't know yet', listed plainly.
7. FAQ with 3 questions from search suggestions or People Also Ask for the news terms.

400 to 900 words. Article schema with `datePublished` and `dateModified` via schema-generator.
Link to 2 related client pages, and add a link to the new page from the most related existing one.

## Check before the gates

- Every fact about the news links to the primary source and matches it. Re-open the source and
  confirm the quote and numbers.
- No forecast stated as fact. A prediction is labeled as the client's view.
- Then voice-validator, aeo-checker, and the gates. Mark the task client-visible.

## After it ships

Note the URL and publish time in the draft's `shipped:` block. Add the news terms to the next
tracking round's candidate prompts file, `research/prompts/candidates.md`, with the date.

## Hard rules

- Never quote or paraphrase a paywalled source beyond its headline.
- No page about layoffs, lawsuits or security incidents at a named company without the risk gate's
  named human clearing it.
- Print a final plain-text line: TREND: {client} {slug} source {news_date}
