"""Load facts that were read outside the daily run, for days before the graph began.

The file holds links, short quotes and facts, never article text. Every row passes the same rules on names, types
and direction as the daily run, but no second reading by a model. Loading a file twice changes nothing."""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path

from .collect import article_id, clean_url
from .extract import is_entity
from .ontology import ENTITY_TYPES, EVENT_KINDS, EVENT_RELATIONS, SECTORS, STATUSES, allowed
from .schema import Article, RawEntity
from .text import key


def problem(fact: dict, types: dict[str, str]) -> str | None:
    subject, relation, target = fact["subject"], fact["relation"], fact["object"]
    kinds = [types.get(subject), types.get(target)]
    if None in kinds:
        return "no type given"
    if fact["status"] not in STATUSES:
        return "unknown status"
    if relation in EVENT_RELATIONS:
        return None if "event" in kinds else "no event"
    if not all(kind in ENTITY_TYPES for kind in kinds) or not allowed(relation, *kinds):
        return "types do not fit"
    return None if is_entity(subject, kinds[0]) and is_entity(target, kinds[1]) else "not a name"


def load(path, store) -> dict:
    """Check the whole file first, then add it. Returns counts."""
    content = json.loads(Path(path).read_text(encoding="utf8"))
    types, events, wrong = content["types"], content.get("events", {}), []
    for row in content["articles"]:
        for fact in row["facts"]:
            reason = problem(fact, types | dict.fromkeys(events, "event"))
            if reason:
                wrong.append(f"{row['url']}: {fact['subject']} {fact['relation']} {fact['object']}: {reason}")
    wrong += [f"{name}: unknown event kind" for name, kind in events.items() if kind not in EVENT_KINDS]
    wrong += [f"{name}: unknown sector" for name, sector in content.get("sectors", {}).items() if sector not in SECTORS]
    if wrong:
        raise ValueError("\n".join(wrong))
    total = {"articles": 0, "new_facts": 0, "confirmed_facts": 0}
    for row in content["articles"]:
        article = Article(id=article_id(row["url"]), url=clean_url(row["url"]), title=row["title"],
                          publisher=row["publisher"], published=date.fromisoformat(row["published"]))
        if article.id in store.articles:
            continue
        names = dict.fromkeys(n for f in row["facts"] for n in (f["subject"], f["object"]))
        entities = [RawEntity(name=n, type="event", description=events[n]) if n in events else RawEntity(name=n, type=types[n])
                    for n in names]
        facts = [{"day": None, "amount": "", "detail": "", **f, "evidence": [f.get("quote", "")]} for f in row["facts"]]
        new, confirmed = store.add(article, entities, facts)
        store.articles[article.id]["reader"] = content["reader"]
        total = {"articles": total["articles"] + 1, "new_facts": total["new_facts"] + new,
                 "confirmed_facts": total["confirmed_facts"] + confirmed}
    for name, sector in content.get("sectors", {}).items():  # Saves the daily run from asking about them.
        name = store.fixed.get(("org", key(name, "org")), name)
        eid = store.index.get(("org", key(name, "org")))
        if eid and not store.entities[eid].get("sector"):
            store.entities[eid]["sector"] = sector
    return total
