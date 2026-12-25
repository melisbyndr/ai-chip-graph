"""Give each company one sector. Asked once per company, not once per article."""
from __future__ import annotations

from collections import defaultdict
from typing import Literal

from .ontology import ALL_RELATIONS, SECTORS
from .schema import Strict

ASK = """Name the main business of each company. You get what a news graph knows about it: a short description and a few facts.
Rely on those, and on what is commonly known when the company is well known. Pick unknown when neither tells you.
- investment is for venture funds, banks and other investors
- AI models is for companies that train their own general models; AI applications is for those that build products with AI
- a company that rents out computing power is cloud and data centers"""


class Row(Strict):
    company: int
    sector: Literal[tuple(SECTORS) + ("unknown",)]


class Rows(Strict):
    companies: list[Row]


def classify(store, client, limit: int = 60, batch: int = 20) -> int:
    """Fill in companies that have no sector yet, the best connected first. Unknown ones are asked again when they have more facts."""
    facts = defaultdict(list)
    for fact in store.facts.values():
        s, o = fact["subject"], fact["object"]
        line = f"{store.entities[s]['name']} {ALL_RELATIONS[fact['relation']].phrase} {store.entities[o]['name']}"
        facts[s].append(line)
        facts[o].append(line)
    todo = [e for e in facts if store.kind(e) == "company" and not store.entities[e].get("sector")
            and len(facts[e]) > store.entities[e].get("sector_asked", 0)]
    todo = sorted(todo, key=lambda e: (-len(facts[e]), e))[:limit]
    done = 0
    for start in range(0, len(todo), batch):
        group = todo[start:start + batch]
        rows = client.ask(ASK, {"companies": {i: {"name": store.entities[e]["name"], "description": store.entities[e].get("description", ""),
                                                  "facts": facts[e][:5]} for i, e in enumerate(group, 1)}}, Rows).companies
        for row in rows:
            if 0 < row.company <= len(group):
                entity = store.entities[group[row.company - 1]]
                entity["sector_asked"] = len(facts[group[row.company - 1]])
                if row.sector != "unknown":
                    entity["sector"] = row.sector
                    done += 1
    return done
