"""Link names to Wikidata, so spellings of one organisation share an ID. Unsure means no link."""
from __future__ import annotations

import json
from urllib.parse import urlencode

from .collect import get
from .text import key

HINTS = {
    "company": ("company", "corporation", "manufacturer", "startup", "business", "developer", "subsidiary", "firm",
                "enterprise", "conglomerate", "provider", "chipmaker", "maker"),
    "organization": ("agency", "government", "department", "university", "organization", "organisation", "commission",
                     "institute", "court", "ministry", "union", "regulator", "council"),
    "place": ("country", "state", "city", "region", "capital", "county", "province", "island", "municipality"),
}


class Wikidata:
    def __init__(self, cache: dict | None = None, fetch=get):
        self.cache, self.fetch = cache if cache is not None else {}, fetch

    def __call__(self, name: str, kind: str) -> dict | None:
        if kind not in HINTS:  # People and products have too many namesakes to link by name.
            return None
        slot = f"{kind}|{name}"
        if slot not in self.cache:
            query = urlencode({"action": "wbsearchentities", "search": name, "language": "en", "format": "json", "limit": 7})
            try:
                hits = json.loads(self.fetch("https://www.wikidata.org/w/api.php?" + query)).get("search", [])
            except Exception:
                return None  # Not cached, so the next run tries again.
            self.cache[slot] = self._pick(name, kind, hits)
        return self.cache[slot]

    @staticmethod
    def _pick(name, kind, hits):
        group = "place" if kind == "place" else "org"
        for hit in hits:
            text = (hit.get("description") or "").lower()
            spelled = {key(hit.get("label", ""), group), key((hit.get("match") or {}).get("text", ""), group)}
            if key(name, group) in spelled and any(h in text for h in HINTS[kind]):
                return {"qid": hit["id"], "description": hit["description"]}
        return None
