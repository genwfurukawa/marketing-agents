# Worked example: Gong (gong.io)

A real scan, run on Dec 1, 2026, so you can try every audit skill before you have data of your own.
A worked example, not advice to Gong.

- `questions.csv`: 25 buyer questions, written with `/audit-questions` rules.
- `citation-map.csv`: one row per question per engine.
  - ChatGPT: OpenAI search API (`gpt-5-search-api`), one run.
  - Perplexity: Search API, one run. It returns ranked sources and no answer text, so `named` is `n/a`.
    `linked` checks the top 10 sources; the `sources` column keeps the top 5 only, so a few rows say
    `linked=yes` with `your_links=0`.
  - `winner_type` is empty on purpose. Run `/audit-classify` on this file to fill it.

Because `sources` keeps only the top 5 or 6 per answer, the Source Control Rate you compute from this
file will not match the full-scan figure (5 of 402 links, 1.2%). Use the file for practice, not as Gong's number.

Try it:

```
/audit-classify audit/example/gong
/audit-cluster audit/example/gong
/audit-fixes audit/example/gong
```
