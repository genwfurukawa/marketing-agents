# The AI Visibility Checklist (Lesson 2, Dec 3, 2026)

25 yes/no checks. Each takes under two minutes to verify. A "no" is a fix. Source of truth for the Google Sheet tab "Checklist".

Examples come from the Dec 1, 2026 test run (`test-run/numbers.md`): 25 buyer questions per company, ChatGPT (OpenAI search API) and Perplexity (Search API, top 10), one run each.

## A. Can AI reach your pages?

| # | Check | How to check (under 2 min) | If no, the fix |
|---|---|---|---|
| A1 | robots.txt does not block AI crawlers (GPTBot, OAI-SearchBot, ChatGPT-User, PerplexityBot, ClaudeBot, Google-Extended) | Open yoursite.com/robots.txt. Search for each name and for a blanket `Disallow: /` | Remove the Disallow lines for the crawlers you want to be cited by |
| A2 | Your CDN or firewall is not blocking AI bots | Cloudflare: Security > Bots, and AI Crawl Control. Other CDNs: bot rules | Allow the search and user-fetch bots. You can still block training-only bots |
| A3 | Your main content is in the HTML, not loaded only by JavaScript | Right-click > View page source. Search for a sentence from the page | Server-render or pre-render key pages |
| A4 | Key pages are in your sitemap and indexed in Bing | Bing Webmaster Tools > URL inspection. Copilot answers from Bing | Submit the sitemap to Bing. Turn on IndexNow |
| A5 | Old URLs that AI still cites don't return 404 | Paste every URL from your own domain in your citation map into a status checker | 301 each dead URL to the closest live page |

## B. Do you have a page for each question?

| # | Check | How to check | If no, the fix |
|---|---|---|---|
| B1 | A page that answers your main category question ("best [category] for [buyer]") | Ask it in ChatGPT. Is any page of yours linked? | Publish a criteria-led guide to choosing a [category], honest about who you're not for |
| B2 | A comparison page for each main rival ("[You] vs [Rival]") | Search your sitemap for "vs" | One page per rival. Gong has none in its 1,595-URL sitemap; Avoma has one for Gong vs Chorus, Gong vs Clari and Gong pricing, and they get cited |
| B3 | An alternatives page ("[Rival] alternatives") | Same | Publish it. If you don't, a rival or a listicle answers it |
| B4 | A page per use case or buyer, in their words | List your top 3 use cases. Is each a page, titled the way the buyer says it? | One page per use case, titled with the buyer's phrase |
| B5 | A pricing page with numbers AI can quote | Open your pricing page. Is there a number or a range? | Publish a range or a starting price. Gong's pricing page has no number; ChatGPT cites Avoma's "Gong pricing" post, which quotes a median contract |

## C. Can AI quote the answer?

| # | Check | How to check | If no, the fix |
|---|---|---|---|
| C1 | The answer is in the first 60 words | Read the top of the page. Does it answer the title's question? | Add a 2 to 4 sentence TL;DR under the H1 |
| C2 | Headings are the buyer's questions | Read only the H2s. Would a buyer type them? | Rewrite H2s as questions ("Which teams should choose Gong?") |
| C3 | There's a table, a list of steps or an FAQ | Scan the page | Add a comparison table, numbered steps or an FAQ block |
| C4 | Specific numbers with a named source | Count the numbers on the page. Is each one sourced? | Add 3 or more sourced figures ("Vendr data across 1,146 purchases") |
| C5 | A visible "Updated" date in the last 90 days | Look under the title | Refresh the page and show the date. Avoma's two winning pages were updated Nov 26 and Nov 29 |
| C6 | Schema: Article plus FAQPage (and Product or SoftwareApplication where it fits) | View source, search `application/ld+json` | Add JSON-LD. Avoma's Clari vs Gong page has Article, FAQPage and SoftwareApplication |
| C7 | A named author with a reason to trust them | Look for a byline and a bio | Add a byline and a one-line bio |
| C8 | Each section makes sense on its own | Read one H2 section with nothing around it | Repeat the subject in each section. AI lifts passages, not whole pages |

## D. Does AI describe you correctly?

| # | Check | How to check | If no, the fix |
|---|---|---|---|
| D1 | The same one-line description everywhere | Compare your homepage, About, LinkedIn, G2 and Crunchbase | Pick one sentence. Paste it in all five |
| D2 | AI gets you right when asked directly | Ask ChatGPT, Gemini and Perplexity "What is [you]?" | Fix the source it got wrong. Gemini mixed SuperMarketers up with supermarketers.com, a salad company |
| D3 | You count every domain you own | List your domains: help center, docs, product sites, your own blog | Add them all to "own" in your map. Intercom's Fin product lives on fin.ai: 8 extra citations |
| D4 | Review profiles are current | Open your G2, Capterra and Trustpilot pages | Update them. ChatGPT cited Trustpilot for "Gong reviews" |

## E. Who wins instead, and what do you do about it?

| # | Check | How to check | If no, the fix |
|---|---|---|---|
| E1 | For every question you lose, you know what type of page won | Mark the top source: rival page, listicle, review site, community, or docs | Each type has a different fix (E2 and E3, B2 to B5) |
| E2 | You're on the listicles that get cited | List the "best [category]" posts in your map | Email the author with one proof point and ask to be added |
| E3 | You answer the community threads that get cited | List Reddit and forum URLs in your map | Answer as yourself, say who you are, help first |

## The checker (before you act on any of this)

The AI that writes the audit summary is not the AI that checks it. Paste the summary and the citation map into a different model with `prompts/checker.md`. It marks each claim SUPPORTED, WRONG or NOT IN SOURCE.
