---
# Draft frontmatter. Every draft carries this through APPROVE (see gates/).
# There is no `status:` field. Keep status in your task tracker, in one place.

id:                          # {YYYY-MM-DD}-{slug}-{nnn}
client:                      # client slug, matches clients/{slug}/
task:                        # id or link of the task this came from
format:                      # audit | playbook | build | reaction | straight-talk | article
channel:                     # youtube | linkedin | blog | email | aeo-page
build_attempts: 1            # third failure goes to Blocked, not a fourth rebuild
builder_model:               # opus | sonnet | gpt. The checker MUST differ.

sources:                     # every factual claim resolves to one of these
  # - brain/proof/<slug>.md
  # - brain/positions.md#<anchor>

gates:                       # pending | pass | fail. Set by the gate pass, never by the builder.
  source: pending
  fabrication: pending
  voice: pending
  structure: pending
  fit: pending
  risk: pending
checker_model:               # filled by the gate pass; a pass where this equals
                             # builder_model is invalid (acceptance test 8)

approval:                    # the human Ship decision. No record, no ship.
  by:
  at:
  decision:                  # approve | revise | kill
  note:

shipped:
  url:
  at:
---

# {Title}

{Answer-first opening. One sentence that answers the title question before any
setup. The Structure gate fails a draft that warms up first.}

## {Interrogative heading}

{Body. Every factual claim carries a source from the `sources:` list above.
A claim with no source is cut or marked [NEEDS SOURCE]; it does not ship.}
