# Error notes

Cases worth remembering. "One step" asks for names and facts in one prompt. "Two steps" finds the names first, then asks for each pair whether a relation is stated and which one.

| Case | What the article says | Expected | One step gave | Two steps |
| --- | --- | --- | --- | --- |
| A. Many names in one sentence (Micron, Tom's Hardware, 21 Dec 2026) | Alibaba, ByteDance and Tencent want to renegotiate their agreements with Samsung and SK hynix | Samsung and SK hynix each `SUPPLIES` the three companies, 6 facts | None of the 6 | **Also none of the 6** (first version, gpt-oss-20b). The pairs were asked, and the model answered "no relation" to all of them. It was given 12 pairs and a whole passage at once. Follow-up on this one article: asking with only the sentence still gave none. Asking with the whole passage, but only pairs from that sentence together, gave all 6 as `PARTNERS_WITH`. Pairs are now grouped by sentence; in the full pipeline the combined reader still found none of the 6 |

## Context

On the Micron sentence, the pairs got 0 of 6 with the sentence alone and 6 of 6 with the whole passage (one try each). Pair questions now also get the opening of the article, and the second reading sees the text around each citation. Not measured on the full pipeline yet.

## Decisions

- Rumoured plans enter the graph with the status `rumoured`.
- A product named only for comparison enters as `PRODUCT_OF` its maker. `LAUNCHES` is kept for launches the article reports.
- Groups described in words, such as "Chinese AI firms", enter as type `group`. Single vague words such as "customers" do not. This rule was made after the final test was scored: with it, precision of the one-step reader on that test is 86 of 101 instead of 77 of 101. The output itself did not change.
- Developments that are not a link between two names, such as new terms of service, become `event` nodes. First run on the Epic Games article: Epic Games `ANNOUNCES` "bans AI models from training on its games", 13 December 2026, applies from January.

## Planned: long-term test of graph memory

Question: does showing the model what the graph already knows about two names improve its answers as the graph grows?

- Every day, pairs the graph knows something about are asked twice, with and without that knowledge. Only the answer without it enters the graph during the test.
- Both answers are saved with the date, the graph size, the model and the prompt version.
- Once a month, a sample of the pairs where the answers differ is labelled by a person who cannot see which answer is which.
- Compare how often each side was right, by month and by graph size. A new model or prompt starts a new series.
- Memory is switched on only if it wins clearly on at least 50 labelled differences.
