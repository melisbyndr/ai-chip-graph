"""newsgraph update | backfill | sync | ask"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time

from .llm import Client
from .store import Store


def publish(store: Store, site="docs/graph.json"):
    Path(site).parent.mkdir(parents=True, exist_ok=True)
    Path(site).write_text(json.dumps(store.snapshot(), ensure_ascii=False, separators=(",", ":")), encoding="utf8")


def process(article, client, store, trace=None, ask_pairs=False) -> dict:
    """Read one article into the store. Returns what happened, for the run log."""
    from . import events
    from .extract import entities, propose, verify
    from .pairs import combined
    row = {"article": article.id, "title": article.title, "outcome": "ok"}
    start = time.perf_counter()
    try:
        extraction = (combined if ask_pairs else propose)(article, client)
        facts, dropped = verify(article, extraction, client)
        row.update(proposed=len(extraction.facts), accepted=len(facts), dropped=dict(dropped))
        try:
            more_entities, happened = events.read(article, client, store)
        except ValueError:  # A failed event step must not lose the other facts.
            more_entities, happened = [], []
        row["events"] = sum(e.type == "event" for e in more_entities)
        row["new"], row["confirmed"] = store.add(article, entities(extraction) + more_entities, facts + happened)
        if trace is not None:
            trace.append({"article": article.model_dump(mode="json"), "extraction": extraction.model_dump(), "facts": facts})
    except ValueError as error:  # Bad model output: skip the article, keep the run.
        row["outcome"] = f"failed: {str(error)[:80]}"
    finally:
        row["seconds"] = round(time.perf_counter() - start, 1)
    return row


def update(args):
    from .collect import Reader, discover, load_config
    from .sectors import classify
    from .wikidata import Wikidata
    if Client().needs_key:
        print("::warning::GROQ_API_KEY is not set, so no news was read. See setup/SETUP.md.")
        return
    data = Path(args.data)
    cache_file, seen_file = data / "wikidata.json", data / "seen.json"
    cache = json.loads(cache_file.read_text(encoding="utf8")) if cache_file.exists() else {}
    seen = json.loads(seen_file.read_text(encoding="utf8")) if seen_file.exists() else {}
    store = Store(data, lookup=Wikidata(cache))
    config, client, reader = load_config(args.config), Client(), Reader()
    limit = args.limit or config["max_articles"]
    print("Looking for articles")
    links = discover(config, set(seen) | set(store.articles))
    print(f"{len(links)} new links, reading up to {limit}")
    rows, trace, begin = [], [] if args.trace else None, time.time()
    today = datetime.now(timezone.utc).date().isoformat()
    read = 0
    for link in links:
        if read >= limit or time.time() - begin > args.minutes * 60:
            break
        try:
            article = reader.read(link)
        except Exception as error:
            print(f"  - {link['title'][:70]}: {type(error).__name__}")
            article = None
        if article is None:
            seen[link["id"]] = today
            continue
        read += 1
        row = process(article, client, store, trace, config.get("ask_pairs", False))
        if not row["outcome"].startswith("failed"):
            seen[link["id"]] = today
        rows.append(row)
        print(f"  {row['outcome']:>9} {row.get('accepted', 0):>2}/{row.get('proposed', 0):<2} {row['seconds']:>5}s  {article.title[:80]}", flush=True)
        store.save()  # A timeout never loses finished work.
        cache_file.write_text(json.dumps(cache, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf8")
        seen_file.write_text(json.dumps(seen, indent=0, sort_keys=True) + "\n", encoding="utf8")
    if args.trace:
        Path(args.trace).parent.mkdir(parents=True, exist_ok=True)
        with open(args.trace, "a", encoding="utf8") as file:
            file.writelines(json.dumps(t, ensure_ascii=False) + "\n" for t in trace)
    if not rows:
        print("Nothing new")
        return
    try:
        print(f"Sectors added for {classify(store, client)} companies")
        store.save()
    except ValueError as error:  # They are asked again tomorrow.
        print(f"Sectors skipped: {error}")
    failed = sum(r["outcome"].startswith("failed") for r in rows)
    summary = {"day": today, "model": client.model, "read": len(rows), "failed": failed,
               "proposed": sum(r.get("proposed", 0) for r in rows), "accepted": sum(r.get("accepted", 0) for r in rows),
               "new_facts": sum(r.get("new", 0) for r in rows), "confirmed_facts": sum(r.get("confirmed", 0) for r in rows),
               "dropped": dict(sum((Counter(r.get("dropped", {})) for r in rows), Counter())),
               "tokens": client.tokens, "minutes": round((time.time() - begin) / 60, 1)}
    with open(data / "runs.jsonl", "a", encoding="utf8", newline="\n") as file:
        file.write(json.dumps(summary) + "\n")
    publish(store, args.site)
    print(json.dumps(summary, indent=1))
    if failed == len(rows):
        raise SystemExit("Every article failed. Check the model settings.")


def backfill(args):
    from .backfill import load
    store = Store(args.data)
    print(json.dumps(load(args.file, store)))
    store.save()
    publish(store, args.site)


def sync(args):
    from .neo4j_sync import sync as load
    uri = os.getenv("NEO4J_URI")
    if not uri:
        print("NEO4J_URI is not set, skipping Neo4j")
        return
    print(json.dumps(load(Store(args.data).snapshot(), uri, os.getenv("NEO4J_USERNAME", ""), os.getenv("NEO4J_PASSWORD", ""),
                          os.getenv("NEO4J_DATABASE") or None)))


def ask(args):
    from .ask import ask as answer
    reply = answer(args.question, Store(args.data).snapshot(), Client())
    print(reply["answer"])
    for fact in reply["facts"]:
        print(f"\n- {fact['claim']}\n  \"{fact['quote']}\"\n  {fact['url']}")


def main():
    parser = argparse.ArgumentParser(prog="newsgraph", description=__doc__)
    commands = parser.add_subparsers(required=True)
    p = commands.add_parser("update", help="read new articles into the graph")
    p.add_argument("--limit", type=int)
    p.add_argument("--minutes", type=float, default=45, help="stop starting new articles after this long")
    p.add_argument("--config", default="config/sources.toml")
    p.add_argument("--site", default="docs/graph.json")
    p.add_argument("--trace", help="also save article text and raw output here; keep it private")
    p.set_defaults(run=update)
    p = commands.add_parser("backfill", help="load a file of facts from older news")
    p.add_argument("file")
    p.add_argument("--site", default="docs/graph.json")
    p.set_defaults(run=backfill)
    commands.add_parser("sync", help="load the graph into Neo4j").set_defaults(run=sync)
    p = commands.add_parser("ask", help="answer a question from the graph")
    p.add_argument("question")
    p.set_defaults(run=ask)
    for p in commands.choices.values():
        p.add_argument("--data", default="data")
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
