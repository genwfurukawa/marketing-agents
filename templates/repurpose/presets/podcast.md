# Preset: podcast or interview

For a recorded conversation with a guest, where both sides expect it to be
published.

## Consent

- The guest agreed to the recording being published. Confirm that before any
  build skill runs, and write it in `range.json` notes.
- Send the guest the clip list and quotes before they go out. Their approval
  goes in `range.json` notes with the date.
- Anything the guest asks to cut is excluded in `range.json`.

## What capture looks for

| Moment type | In an interview it is |
|---|---|
| `hook` | The guest's most surprising claim or story |
| `story` | A before/after told by the guest |
| `stat` | A number the guest gave. Source: the guest, on the date of the recording |
| `definition` | A term the guest explained |
| `disagreement` | Where host and guest disagreed. Usually the best clip |
| `advice` | One thing the guest says the listener should do |

## Default assets

| Asset | From | Built with |
|---|---|---|
| Episode audio + metadata | the full range | `repurpose-podcast` |
| Long-form video | the full range | `repurpose-longform` |
| 4 to 6 guest clips | `hook`, `story`, `disagreement` | `repurpose-shorts` |
| YouTube packaging | all | `repurpose-youtube` (title names the guest only if they are known to the audience) |
| Show notes / blog post | `advice` + `definition` | `repurpose-site` |
| 2 LinkedIn posts | one `story`, one `advice` | `repurpose-social` (tag the guest) |
| Newsletter section | the `hook` | `repurpose-email` |
| Guest share kit | the clips + 2 suggested captions | a recipe file, sent to the guest |

## Gate additions

- Fabrication gate: a number the guest said is quoted as theirs ("Guest said
  X"), never stated as fact in your voice unless you can source it.
- Risk gate: anything the guest says about a named third party goes to a human.
