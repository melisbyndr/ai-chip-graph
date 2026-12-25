# AI & chip news graph

A knowledge graph of the AI and chip industry that builds itself from the news. It finds articles, reads them with an open-weight model, checks every fact against the sentence it came from, and updates a Neo4j database and a public site.

Each fact links two named things and keeps its source:

`Founders Fund` → `INVESTS_IN` → `Cognition` → `LAUNCHES` → `Devin`

## Results so far

On 15 articles from December 2026 that the reader had never been run on:

| | Found |
| --- | --- |
| Expected facts it found | 43 of 69 (62%) |
| Facts it added that are right | 86 of 101 (85%) |

- The labels were drafted by Claude from the article text before any output was seen. No person has checked them yet.
- The right-or-wrong check was also done by Claude. It counts described groups such as "Chinese AI firms" as valid, a rule set after the test was scored. Without it, 77 of 101 are right.
- Events, `PRODUCT_OF`, groups and the sector step came after this test. They have not been measured yet.
- The model is gpt-oss-20b. On five articles it beat Gemma 4 E4B and Qwen 3.5 9B.

[eval/NOTES.md](eval/NOTES.md) shows a case it still gets wrong.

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

## Run it

```bash
pip install -e .
export LLM_API_KEY=...        # free Groq key
newsgraph update --limit 5    # read new articles
newsgraph sync                # load Neo4j, needs NEO4J_URI, NEO4J_USERNAME and NEO4J_PASSWORD
newsgraph ask "Who invests in Cognition?"
```

Any OpenAI-compatible server works. For Ollama, set `LLM_BASE_URL=http://localhost:11434/v1` and `LLM_MODEL=gpt-oss:20b`.

[setup/SETUP.md](setup/SETUP.md) turns on the free daily update. The files in `data/` are the source of truth; Neo4j and the site can be rebuilt from them.

Article text is never stored here. The repository keeps links and quotes of at most 25 words.

[DECISIONS.md](DECISIONS.md) lists the choices, the problems found and what fixed them.

## Background

I built the first version of this idea in 2024; that code is lost. I rebuilt it in December 2026, with Claude as coding assistant.
