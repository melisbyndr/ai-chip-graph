"""The graph as three JSON files. Git history is the audit log; Neo4j and the site are built from it.

entities.json  one record per real-world thing, with every spelling seen
facts.json     one record per (subject, relation, object), with one source entry per article
articles.json  links and dates of what was read, never the text
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
import re
from pathlib import Path
import tomllib

from .ontology import GROUP, ALL_RELATIONS
from .schema import Article, RawEntity
from .text import key

ORDER = {"rumoured": 0, "announced": 1, "in_effect": 2, "ended": 3}
QUOTE_WORDS = 25


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-") or sha256(text.encode()).hexdigest()[:8]


def short(quote: str) -> str:
    words = quote.split()
    return " ".join(words[:QUOTE_WORDS]) + (" …" if len(words) > QUOTE_WORDS else "")


def fact_id(subject: str, relation: str, target: str) -> str:
    return sha256(f"{subject}|{relation}|{target}".encode()).hexdigest()[:16]


class Store:
    def __init__(self, folder="data", aliases="config/aliases.toml", lookup=None, removed="config/removed.toml"):
        self.folder, self.lookup = Path(folder), lookup
        self.entities = self._read("entities.json")
        self.facts = self._read("facts.json")
        self.articles = self._read("articles.json")
        wrong = tomllib.loads(Path(removed).read_text(encoding="utf8")) if removed and Path(removed).exists() else {}
        self.removed = {fact_id(f["subject"], f["relation"], f["object"]) for f in wrong.get("fact", [])}
        self.facts = {i: f for i, f in self.facts.items() if i not in self.removed}
        table = tomllib.loads(Path(aliases).read_text(encoding="utf8")) if aliases and Path(aliases).exists() else {}
        self.countries = {key(a, "org"): name for a, name in table.pop("country", {}).items()}
        self.countries |= {key(a, "org"): name for a, name in table.get("place", {}).items()}
        self.fixed = {(g, key(a, g)): name for g, rows in table.items() for a, name in rows.items()}
        self.index, self.by_qid = {}, {}
        for eid, entity in self.entities.items():
            for k in entity["keys"]:
                self.index[entity["group"], k] = eid
            if entity.get("qid"):
                self.by_qid[entity["qid"]] = eid

    def _read(self, name):
        path = self.folder / name
        return json.loads(path.read_text(encoding="utf8")) if path.exists() else {}

    def save(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        for name, rows in (("entities", self.entities), ("facts", self.facts), ("articles", self.articles)):
            text = json.dumps(dict(sorted(rows.items())), indent=1, ensure_ascii=False)
            (self.folder / f"{name}.json").write_text(text + "\n", encoding="utf8", newline="\n")

    # Entities

    def resolve(self, raw: RawEntity, article: Article, makers: set[str] = frozenset()) -> str:
        """Find or create the entity. Order: known spelling, alias table, maker prefix, Wikidata, new."""
        group, name = GROUP[raw.type], " ".join(raw.name.split())
        if group in ("org", "place") and (country := self.countries.get(key(name, "org"))):
            group, name, raw = "place", country, raw.model_copy(update={"type": "place"})
        name = self.fixed.get((group, key(name, group)), name)
        k = key(name, group)
        eid = self.index.get((group, k))
        if eid is None and group == "org":
            # "Mistral AI" and "Mistral.ai" are Mistral once one of them is known.
            short = re.sub(r"(?:[ .]ai| labs?)$", "", k)
            eid = next((self.index[group, v] for v in (short, *(short + end for end in (" ai", ".ai", " lab", " labs")))
                        if (group, v) in self.index), None)
        if eid is None and group == "thing":
            # "Nvidia Blackwell" and "Blackwell" are one product when the maker is in the story.
            for maker in makers:
                if k.startswith(maker + " ") and len(k) > len(maker) + 3:
                    eid = eid or self.index.get((group, k[len(maker) + 1:]))
                eid = eid or self.index.get((group, f"{maker} {k}"))
        if eid is None and group == "person" and " " not in k:
            # "Nadella" is Satya Nadella when only one known person has that surname.
            same = {e for (g, known), e in self.index.items() if g == "person" and known.split()[-1] == k}
            eid = same.pop() if len(same) == 1 else None
        match = self.lookup(name, raw.type) if eid is None and self.lookup else None
        if eid is None and match:
            eid = self.by_qid.get(match["qid"])
        if eid is None:
            eid = f"{group}:{slug(k)}"
            while eid in self.entities:
                eid += "-2"
            self.entities[eid] = {"name": name, "group": group, "types": {}, "keys": [], "names": {},
                                  "first_seen": article.published.isoformat(), **({"description": raw.description} if raw.description else {}), **(match or {})}
            if match:
                self.by_qid[match["qid"]] = eid
        entity = self.entities[eid]
        entity["first_seen"] = min(entity["first_seen"], article.published.isoformat())  # Older news can arrive later.
        for spelling in {k, key(raw.name, group)}:
            if spelling not in entity["keys"] and self.index.get((group, spelling), eid) == eid:
                entity["keys"].append(spelling)
                self.index[group, spelling] = eid
        entity["types"][raw.type] = entity["types"].get(raw.type, 0) + 1
        entity["names"][raw.name] = entity["names"].get(raw.name, 0) + 1
        return eid

    # Facts

    def add(self, article: Article, entities: list[RawEntity], facts: list[dict]) -> tuple[int, int]:
        """Merge one article. Returns (new facts, facts that gained a source)."""
        if article.id in self.articles:
            return 0, 0
        makers = {key(self.fixed.get(("org", key(e.name, "org")), e.name), "org") for e in entities if e.type == "company"}
        wanted = {f[side] for f in facts for side in ("subject", "object")}
        ids = {}
        for entity in sorted(entities, key=lambda e: e.type == "person" and " " not in e.name):  # Full names first.
            if entity.name in wanted and entity.name not in ids:
                ids[entity.name] = self.resolve(entity, article, makers)
        self.articles[article.id] = article.model_dump(mode="json", exclude={"text", "id"})
        new = grown = 0
        made = [{**f, "relation": "PRODUCT_OF", "subject": f["object"], "object": f["subject"], "status": "in_effect",
                 "day": None, "amount": "", "detail": ""} for f in facts if f["relation"] == "LAUNCHES"]
        for fact in facts + made:  # Whoever launches a product is its maker.
            s, o = ids[fact["subject"]], ids[fact["object"]]
            if s == o:
                continue
            if ALL_RELATIONS[fact["relation"]].symmetric:
                s, o = sorted((s, o))
            fid = fact_id(s, fact["relation"], o)
            if fid in self.removed:
                continue
            record = self.facts.setdefault(fid, {"subject": s, "relation": fact["relation"], "object": o, "sources": {}})
            if article.id in record["sources"]:
                continue
            new, grown = new + (not record["sources"]), grown + bool(record["sources"])
            record["sources"][article.id] = {
                "published": article.published.isoformat(), "status": fact["status"], "day": fact["day"],
                "amount": fact["amount"], "detail": fact["detail"], "quote": short(fact["evidence"][0])}
        return new, grown

    # Views

    def kind(self, eid: str) -> str:
        return Counter(self.entities[eid]["types"]).most_common(1)[0][0]

    def sector(self, eid: str) -> str | None:
        return self.entities[eid].get("sector") if self.kind(eid) == "company" else None

    def current(self, fid: str) -> dict:
        """What the newest reporting says. On one day, the most advanced status wins."""
        fact = self.facts[fid]
        history = sorted(fact["sources"].items(), key=lambda kv: (kv[1]["published"], ORDER[kv[1]["status"]]))
        latest = history[-1][1]

        def last(field):
            return next((row[field] for _, row in reversed(history) if row[field]), None)
        return {"id": fid, "subject": fact["subject"], "relation": fact["relation"], "object": fact["object"],
                "status": latest["status"], "day": last("day"), "amount": last("amount"), "detail": last("detail"),
                "first_seen": history[0][1]["published"], "last_seen": latest["published"], "sources": len(history),
                "history": [{"article": a, **row} for a, row in history]}

    def snapshot(self) -> dict:
        facts = [self.current(f) for f in self.facts]
        used = {f[s] for f in facts for s in ("subject", "object")}
        entities = [{"id": e, "name": self.entities[e]["name"], "type": self.kind(e), "sector": self.sector(e),
                     "description": self.entities[e].get("description"), "qid": self.entities[e].get("qid"),
                     "aliases": sorted(set(self.entities[e]["names"]) - {self.entities[e]["name"]})} for e in sorted(used)]
        cited = {h["article"] for f in facts for h in f["history"]}
        return {"entities": entities, "facts": sorted(facts, key=lambda f: (f["last_seen"], f["sources"], f["id"]), reverse=True),
                "articles": {a: row for a, row in self.articles.items() if a in cited},
                "read": len(self.articles), "updated": max((a["published"] for a in self.articles.values()), default=None)}
