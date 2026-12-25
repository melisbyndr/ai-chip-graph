"""Answer a question from the graph, citing facts. Follows links two steps from the names in the question."""
from __future__ import annotations

from collections import defaultdict

from .ontology import ALL_RELATIONS
from .schema import Strict
from .text import mentioned

ANSWER = """Answer the question using only the numbered facts from a news knowledge graph.
Combine facts when needed. Mention the status when a fact is rumoured, only announced, or ended.
If the facts do not answer the question, say so in one sentence. Use at most 120 words.
List the numbers of the facts you used."""


class Answer(Strict):
    answer: str
    facts: list[int]


def line(fact: dict, names: dict[str, str]) -> str:
    extra = "; ".join(x for x in (fact["detail"], fact["amount"], fact["day"], fact["status"]) if x)
    return f"{names[fact['subject']]} {ALL_RELATIONS[fact['relation']].phrase} {names[fact['object']]} ({extra})"


def find(question: str, snapshot: dict, limit: int = 60) -> list[dict]:
    """Facts within two steps of the entities named in the question. Direct ones first."""
    sectors = {e["id"] for e in snapshot["entities"] if e["sector"] and mentioned(e["sector"], question)}
    start = {e["id"] for e in snapshot["entities"]
             if any(mentioned(n, question) for n in [e["name"], *e["aliases"]] if len(n) > 1)} | sectors
    links = defaultdict(list)
    for fact in snapshot["facts"]:
        links[fact["subject"]].append(fact)
        links[fact["object"]].append(fact)

    def rank(fact):
        return -((fact["subject"] in start) + (fact["object"] in start)), -fact["sources"]
    near = {f["id"]: f for e in start for f in links[e]}
    ring = {f[s] for f in near.values() for s in ("subject", "object")} - start
    # Skip hubs in the second step: everything is two steps from Nvidia.
    far = {f["id"]: f for e in ring if len(links[e]) <= 15 for f in links[e]} if len(near) < limit else {}
    return (sorted(near.values(), key=rank) + sorted((f for i, f in far.items() if i not in near), key=rank))[:limit]


def ask(question: str, snapshot: dict, client) -> dict:
    names = {e["id"]: e["name"] for e in snapshot["entities"]}
    facts = find(question, snapshot)
    if not facts:
        return {"answer": "The graph has nothing on the names in this question.", "facts": []}
    listing = "\n".join(f"[{i}] {line(f, names)}" for i, f in enumerate(facts, 1))
    reply = client.ask(ANSWER, f"{listing}\n\nQuestion: {question}", Answer, 1500)
    used = [facts[i - 1] for i in dict.fromkeys(reply.facts) if 0 < i <= len(facts)]
    return {"answer": reply.answer, "facts": [{"claim": line(f, names), "quote": f["history"][-1]["quote"],
            "url": snapshot["articles"][f["history"][-1]["article"]]["url"]} for f in used]}
