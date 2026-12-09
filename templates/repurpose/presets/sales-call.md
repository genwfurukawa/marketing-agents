# Preset: sales call

For a discovery call, demo call or any call with a prospect. The prospect is not
the speaker you are publishing. Their words are research, not content.

## Consent

- The prospect is never named, quoted or identifiable in anything public:
  not their company, title, industry niche or numbers.
- Their questions and objections may appear only as paraphrased,
  generalized questions ("buyers often ask...").
- Anything you said on the call (your explanations, your examples) is yours to
  reuse.
- Never use the recording's video or audio publicly. Written assets only.

## What capture looks for

| Moment type | On a sales call it is |
|---|---|
| `question` | A buyer question, in the buyer's words (kept internal) |
| `objection` | A reason not to buy: price, timing, risk, "we already have X" |
| `trigger` | Why they started looking now |
| `language` | Words the buyer uses for the problem, which may differ from yours |
| `proof-gap` | Something they asked you to prove that you could not, on the spot |
| `definition` | Something you explained well |

Add `objection`, `trigger`, `language` and `proof-gap` to `moments.json` as
types. Every one carries a timestamp; none carries a name.

## Default assets

| Asset | Public? | From | Built with |
|---|---|---|---|
| Objection log entry | Internal | each `objection` | append to `brain/CONTEXT.md` with a source line |
| Buyer language list | Internal | `language` | append to `brain/ICP.md` |
| FAQ entries | Public | `question` answered well | `repurpose-site` (FAQ) |
| AEO answer page | Public | the most common `question` | `repurpose-site` (AEO page) |
| LinkedIn post | Public | one `objection` and how you answer it, generalized | `repurpose-social` |
| Follow-up email to the prospect | Private, to them | the call itself | `repurpose-email`, sent by you |
| Battlecard or one-pager | Internal | `objection` + `proof-gap` | a recipe file |
| Proof to build | Internal | each `proof-gap` | a note in the ledger's "next in the queue" |

Skip by default: long-form, Shorts, podcast, quote cards.

## Gate additions

- Risk gate: every public draft is checked for anything that could identify the
  prospect. One hit fails the draft.
