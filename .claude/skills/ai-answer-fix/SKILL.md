---
name: ai-answer-fix
description: "Find what AI answers get wrong or leave out about a client (price, features, category, who it is for, founding facts, competitors it is confused with), trace each error to the page the answer quoted, and draft the fix at that source: the client's own pages, profiles, llms.txt, or a correction request to a third party. Triggers on: 'ChatGPT says the wrong thing about us', 'fix wrong AI answers', 'entity cleanup', 'what does AI say about [client]', 'fact check AI answers'. Drafts fixes; never publishes them."
metadata:
  version: 1.0.0
---

# AI Answer Fix

An AI answer repeats what its sources say. A wrong answer is fixed where it was learned, then
checked in the next tracking round.

Read the client's `config/voice-guide.md` before writing any text a person will read (pages, notes,
pitches, profiles, copy). It wins over every other style note in this file.

## Inputs

1. `brain/truth.md`: the one list of facts that are true. Without it, stop with a BLOCKED line: the truth
   file (template `templates/engine/truth.md`) must be filled with the client first.
2. Answers about the client. Use the newest tracking round's captured answers (each record has
   `answer` and `citations`). Add a fact round when the tracked prompts do not ask about the client
   directly: run these prompts through aeo-engine-scan or `tools/prompt-tracker` and keep the answers.
   - 'What is {brand}?'
   - 'How much does {brand} cost?'
   - 'Who is {brand} for?'
   - '{brand} vs {top competitor}'
   - 'Who founded {brand}?'
   - 'What are alternatives to {brand}?'
3. The client's own profiles: site About and pricing pages, `llms.txt`, LinkedIn company page,
   G2 or Capterra profile, Crunchbase, when public.

## Check

Split each answer into atomic claims about the client. Compare every claim to `brain/truth.md`:

| Verdict | Meaning |
|---|---|
| right | matches a truth line |
| wrong | contradicts a truth line (quote both) |
| stale | was true once; the truth file or decision log dates the change |
| missing | a truth line the answer should carry and does not (price, category, ICP) |
| confused | the client is mixed up with another company or product of a similar name |
| unknown | the truth file says nothing; add a question for the client, never a guess |

Count each verdict per engine. A claim is an error only if it is wrong, stale or confused.

## Trace

For each error, find where it came from:

1. The citations on that answer. Open each and search for the wrong text.
2. If none carry it, the client's own pages and profiles (old pricing pages, cached PDFs, old blog posts).
3. If still not found, mark `source: not found`; the fix becomes adding a clear, quotable statement
   of the right fact on the client's site.

## Draft the fix

One entry per error in `production/drafts/{YYYY-MM-DD}-ai-answer-fixes.md`:

- the wrong claim, the engines that said it, and the count;
- the right fact and its truth line;
- the source and the exact text to change;
- the fix: an edit to a client page (the new sentence, written to be quoted: subject, verb, fact),
  a profile field change, an `llms.txt` line, or a correction request to a third-party editor
  (under 80 words, polite, with a link proving the right fact);
- how to check it: the prompt to re-run and the text that must stop appearing.

Also keep one entity block in the file: the client's one-line description, category, ICP, pricing
wording and founder line, copied from `brain/truth.md`. Every page and profile fix uses these exact
words.

## Hard rules

- The truth file wins. If an AI answer looks more current than the truth file, add a question for
  the client; never edit the truth file from an AI answer.
- Never contact a third party or edit a profile. Drafts only.
- Report error counts as automated reads until a person has checked them. Do not publish them.
- Print a final plain-text line: AIFIX: {client} {errors} errors in {answers} answers, {traced} traced
