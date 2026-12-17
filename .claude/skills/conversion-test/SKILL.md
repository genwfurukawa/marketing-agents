---
name: conversion-test
description: "Design, ship and read one conversion test a month on a client's high-traffic page: pick the page and the one change most likely to raise its primary action, write the variant, set the success metric and sample size before launch, and read the result after. Triggers on: 'A/B test', 'conversion test', 'improve the conversion rate on [page]', 'sharper copy on top pages', 'CRO for [client]', 'read the test'. Builds the variant on a branch; a person launches it."
metadata:
  version: 1.0.0
---

# Conversion Test

One test at a time per client. A test is a decision written down before launch: the page, the
change, the metric, how long it runs, and what result means ship.

Read the client's `config/voice-guide.md` before writing any text a person will read (pages, notes,
pitches, profiles, copy). It wins over every other style note in this file.

## Modes

- **design** (default): pick, spec and build the variant.
- **read**: after the planned end date, read the result and decide.

## Design

### Pick the page

From GA4 (the pull-analytics command's output, `research/ga4/`) for the last 28 days, list
pages with 1,000+ sessions. For each: sessions, primary action (the offer's CTA in config: book a
call, sign up, start trial), and its conversion rate. Pick the page with the most sessions times
(best page's rate minus this page's rate). With no page at 1,000 sessions, pick the highest-traffic
page and use the before/after method below instead of a split test.

### Pick the change

Run the conversion-reviewer agent on the page. From its findings, choose ONE change:
headline, the first screen's promise, the CTA wording or placement, proof near the CTA, or removing
a step from the form. One change per test, so the result has one cause.

### Spec

`production/drafts/tests/{YYYY-MM}-{page-slug}.md`, engine draft frontmatter
(`templates/engine/draft.md`, `format: build`), then:

- hypothesis: 'Changing X to Y will raise Z because (finding, with evidence)';
- control and variant, as exact text or markup;
- primary metric (one), guardrail metric (bounce rate or form errors);
- traffic split 50/50, minimum run 14 days, and the sample size per arm for a 20% relative lift at
  95% confidence and 80% power, computed from the page's current rate (show the numbers);
- decision rule: ship the variant if the primary metric is up and the 95% interval excludes zero;
  otherwise keep control.

### Build

- Split test: the variant as a second version of the page plus an assignment script that sets a
  first-party cookie and sends the arm to GA4 as an event parameter. No third-party testing script
  unless the client already runs one, in which case write the variant for that tool.
- Before/after (low traffic): the variant replaces the page on a set date; compare 28 days before
  and after, and say plainly that this is weaker evidence than a split.

The variant copy passes voice-validator and the fit gate.

## Read

After the end date, pull the arm-level numbers, compute each arm's rate, the difference and its 95%
interval, and apply the decision rule written in the spec. Append the result to the spec file and
one row to `intelligence/tests/log.csv` (`month,page,change,metric,control_rate,variant_rate,diff,ci_low,ci_high,decision`).
A test that did not reach its sample size is 'inconclusive', not a win.

## Hard rules

- Never change the decision rule, metric or end date after launch.
- No test on pricing, legal or checkout pages without the risk gate's named human.
- Print a final plain-text line: TEST: {client} {page} {mode} {decision or 'designed'}
