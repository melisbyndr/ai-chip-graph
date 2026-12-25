# Decisions, problems and fixes

What we decided while building this, which problems we found and what we did about them. Scores come from labels drafted by Claude that no person has checked yet. [eval/NOTES.md](eval/NOTES.md) has the single cases.

## Decisions

| Decision | Why |
| --- | --- |
| One sector, AI and chips | Names repeat across articles, so facts connect |
| Current news and current open-weight models only | The 2024 version is a separate project |
| No paid service | Runs on Colab, GitHub Actions and the free plans of Groq and Neo4j Aura |
| JSON files in git are the source of truth | Neo4j and the site can be rebuilt at any time, and git shows every change |
| Rumoured plans enter, marked `rumoured` | Early signals matter, but must not look like facts |
| `PRODUCT_OF` for ownership, `LAUNCHES` only for a reported launch | "Whose product is it?" and "what came out this week?" are different questions |
| A launch also records `PRODUCT_OF` | Whoever launches a product is its maker |
| A product mentioned only for comparison still enters with its maker | The link is stated and useful |
| Described groups such as "Chinese AI firms" enter as `group` | The fact is valuable even without a proper name. Single vague words such as "customers" stay out |
| Developments such as new terms of service enter as `event` | They matter and are not a link between two names |

## Problems and fixes

| Problem | Example | Fix | Measured result |
| --- | --- | --- | --- |
| The model returned nothing for many passages | 18 of 59 expected facts found in the first test | List names first, then facts | 36 of 59 on the same articles, which had become the development set |
| Checks dropped correct facts | "ChatGPT for Financial Services" and its partners | Accept close spellings, repair wrong citations | Part of the result above |
| The gain did not carry over to new articles | 24 of 72 on 15 new articles, 52 of 58 accepted facts right | List products with their makers, read the opening again when it comes back empty | 43 of 69 on 15 other new articles, 77 of 101 right |
| The second reading rejected plain ownership | "OpenAI's GPT-6.3 Astra" | Accept a possessive maker by rule | Not measured alone |
| Long thinking was slow and unstable | 180 s against 52 s on one article, no more useful facts | Use it only when the opening comes back empty | One article |
| Many names in one sentence | Alibaba, ByteDance and Tencent with Samsung and SK hynix | Ask about each pair, grouped by sentence, with the whole passage | Open. The full pipeline found 0 of 6 before and after grouping |
| One step and two steps miss different facts | 33 and 32 of 51, together 38 | Quick reading first, then pair questions for names left without a fact | Tried on two known articles: about 250 s and 23,000 tokens each. Off by default (`ask_pairs`) until it is measured |
| Invented `USES` facts | OpenAI `USES` Daybreak Red, its own programme | Ownership as its own relation. When it is stated in the same article, `USES` is dropped. Graph memory later | Open |
| Too little context in the checks | The second reading saw the citation and one sentence before it | Show the text around it, and the opening of the article | Open |
| Sectors were missing or wrong | Only 1 sector among 31 companies; venture funds labelled "foundry" | Ask once per company, with what the graph knows about it, not in every article | Local tests only |
| Facts written the wrong way round were thrown away | Epic Games `LEADS` Daniel Vogel | Turn the fact round when only one direction is possible | Local tests only |
| One person became two nodes | Nadella and Satya Nadella | Join a surname when only one known person has it | Local tests only |
| A small model may not be the best one | Same five articles, two steps | Compared four open-weight models | gpt-oss-20b found 32 of 51 expected facts, Gemma 4 E4B 22, Qwen 3.5 9B 21. Ministral 3 14B was stopped after one slow article, where it found 1 of 8 |
| GDELT search often refused requests | HTTP 429 | Hacker News search as main source, GDELT as extra with waiting | Search returned results in a live try |
| Free daily limits | A report of 100 requests a day on Groq, next to 200,000 tokens | 15 articles a day | Estimate from Colab runs, not yet tried on Groq |

## What has run where

- With a real model: the one-step reader on 15 new articles (43 of 69), events on two articles, `PRODUCT_OF` and `group` on the same two.
- On a real Neo4j: loading twice changes nothing, new articles add facts, a removed fact disappears.
- Not run yet: the current version as a whole on new articles, the sector step, the daily workflow on GitHub with Groq and Aura.

## Next

- Measure the current version on 15 articles it has never seen, with and without pair questions.

- Graph memory: show the model what is already known about two names. Tested over months, see [eval/NOTES.md](eval/NOTES.md).
