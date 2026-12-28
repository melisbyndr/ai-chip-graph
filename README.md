# AI & chip news graph

A knowledge graph of the AI and chip industry that builds itself from the news. Every day it finds new articles, reads them with an open-weight model, checks each fact against the sentence it came from, and updates a public site.

**[Open the live graph](https://melisbyndr.github.io/ai-chip-graph/)**

[![The graph around ChatGPT for Financial Services, with its facts and sources on the left](docs/graph.png)](https://melisbyndr.github.io/ai-chip-graph/)

Facts from different articles connect into chains:

`CoreWeave` → `SUPPLIES` → `OpenAI` → `LAUNCHES` → `ChatGPT for Financial Services` → `USES` → `Nasdaq`

Each fact keeps the sentence and the link it came from.

The daily run began on 26 December 2026. Older news, from September 2025 on, was [added afterwards](backfill/2026.json) by Claude from search excerpts, mostly the opening of each article. Those articles are marked `reader` in `data/articles.json`. Their facts always keep the link, but not always a quote, and are not part of the results below.

## How it works

```mermaid
flowchart LR
  A[RSS feeds and web search] --> B[Clean article text]
  B --> C[gpt-oss-20b proposes facts]
  C --> D[Code checks names, types and citations]
  D --> E[Second reading against the cited sentences]
  E --> F[Merge names and repeated facts]
  F --> G[(JSON files in git)]
  G --> H[(Neo4j)]
  G --> I[Site]
```

1. **Find.** Ten feeds, Hacker News search and GDELT. Off-topic, old and already read articles are skipped, and robots.txt is respected.
2. **Read.** Sentences are numbered and sent in passages of about 260 words. The model fills a fixed JSON schema: names, products with their makers, then facts with sentence numbers.
3. **Check with code.** Names must be real names, appear near the cited text and fit the relation. A person can lead a company, a company cannot lead a person.
4. **Check again.** The model sees each claim next to its sentences and rejects what they do not state.
5. **Merge.** Spellings are joined through a normal form, an alias table and Wikidata. A fact reported twice gains a source instead of a duplicate.

| Nodes | Relations |
| --- | --- |
| company, organization, group, person, product, technology, place, event, sector | acquires, invests in, partners with, supplies, competes with, launches, is a product of, uses, leads, regulates, sues, builds in; for events: announces, is involved in, affects |

Every fact has a status (rumoured, announced, in effect, ended), and a date and amount when the article gives them.

The daily run uses GitHub Actions and free services only. It loads the graph into a live Neo4j Aura database. The site reads the same JSON files, so it needs no server.

## Results

On 15 new articles, with the labels published before the run:

| | |
| --- | --- |
| Expected facts it found | 30 of 52 (58%) |
| Facts it added that are right | 80 of 98 (82%) |

So nearly one fact in five is wrong, and wrong facts are not removed by hand. Claude drafted the labels and the judgements, and no person has checked them yet. Events and sectors are not scored.

- [Test details](eval/RESULTS.md), including an earlier test on other articles
- [Decisions](DECISIONS.md): the choices, the problems found and what fixed them
- [Error notes](eval/NOTES.md): a case it still gets wrong

## Run it

```bash
pip install -e .
export LLM_API_KEY=...        # free Groq key
newsgraph update --limit 5    # read new articles
newsgraph backfill backfill/2026.json  # add older news from a file
newsgraph sync                # load Neo4j, needs NEO4J_URI, NEO4J_USERNAME and NEO4J_PASSWORD
newsgraph ask "Who supplies OpenAI?"
```

Any OpenAI-compatible server works. For Ollama, set `LLM_BASE_URL=http://localhost:11434/v1` and `LLM_MODEL=gpt-oss:20b`.

[setup/SETUP.md](setup/SETUP.md) turns on the free daily update. The files in `data/` are the source of truth; Neo4j and the site can be rebuilt from them.

Article text is never stored here. The repository keeps links and quotes of at most 25 words.

## Background

I built the first version of this idea in 2024; that code is lost. I rebuilt it in December 2026, with Claude as coding assistant.
