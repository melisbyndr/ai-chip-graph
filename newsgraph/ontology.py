"""What the graph can say: entity types, relations and which types each relation connects."""
from __future__ import annotations

from typing import NamedTuple

ENTITY_TYPES = {
    "company": "a business, including startups and business units with their own name",
    "organization": "a government, regulator, court, university, standards body or non-profit",
    "group": "an unnamed group described in words, such as Chinese AI firms, cloud providers or US lawmakers",
    "person": "a named individual",
    "product": "a named product, model, chip, service or platform that can be launched or used",
    "technology": "a named technique, process node, architecture or standard, such as HBM4, 2nm or CUDA",
    "place": "a country, state, region or city",
}
SECTORS = {
    "chip design": "designs its own processors, GPUs or accelerators, also when it makes them itself",
    "foundry": "makes chips for other companies",
    "memory": "makes DRAM, HBM, NAND or storage drives",
    "chip equipment": "sells machines, materials or design software for making chips",
    "cloud and data centers": "rents out computing power, or builds and runs data centers or networks",
    "AI models": "trains and releases its own general AI models",
    "AI applications": "sells software or services built with AI",
    "robotics and vehicles": "makes robots, cars, spacecraft or satellites",
    "devices": "makes computers, phones, servers or other hardware",
    "investment": "venture funds, banks and other investors",
    "other": "none of these",
}


class Relation(NamedTuple):
    subjects: set
    objects: set
    meaning: str
    phrase: str
    symmetric: bool = False


ORG = {"company", "organization"}
THING = {"product", "technology"}
RELATIONS = {
    "ACQUIRES": Relation({"company"}, {"company"}, "subject buys all or most of object", "acquires"),
    "INVESTS_IN": Relation(ORG | {"person"}, {"company"}, "subject puts money or equity into object", "invests in"),
    "PARTNERS_WITH": Relation(ORG, ORG, "both sides work together: a deal, joint project, design partner or early customer programme", "partners with", True),
    "SUPPLIES": Relation({"company"}, ORG | {"place"}, "subject sells or provides chips, equipment, capacity or services to object", "supplies"),
    "COMPETES_WITH": Relation({"company"} | THING, {"company"} | THING,
                              "the text presents them as direct rivals", "competes with", True),
    "LAUNCHES": Relation(ORG, {"product"}, "the news is that subject announces, releases or ships object", "launches"),
    "PRODUCT_OF": Relation(THING, ORG, "object makes or owns subject, also when the product is only named in passing (Meta's Muse)", "is a product of"),
    "USES": Relation(ORG | {"product"}, THING | ORG, "subject runs on, is built with or adopts object", "uses"),
    "LEADS": Relation({"person"}, ORG | {"place"}, "subject founded object, or holds, takes or leaves a leadership role there; put the role in detail", "leads"),
    "REGULATES": Relation({"organization", "place"}, ORG | THING | {"place"},
                          "subject investigates, restricts, fines, bans, subsidises or approves object", "takes regulatory action on"),
    "SUES": Relation(ORG | {"person"}, ORG, "subject takes legal action against object", "sues"),
    "BUILDS_IN": Relation({"company"}, {"place"}, "subject builds or operates a factory, data center or office in object", "builds in"),
}
# Developments that are not a link between two names. Read in a separate step by events.py.
EVENT_KINDS = {
    "policy change": "new or changed terms, rules, prices or access conditions of a company or product",
    "security incident": "a breach, attack, vulnerability or serious failure",
    "legal development": "a lawsuit, charge, ruling, settlement or investigation",
    "financial result": "reported revenue, profit, valuation or market move",
    "restructuring": "layoffs, closures, spin-offs or a change of organisation",
    "research result": "a published finding, benchmark or technical result",
}
OWN_EVENTS = {"policy change", "financial result", "restructuring", "research result"}  # The actor does these itself.
EVENT_RELATIONS = {
    "ANNOUNCES": Relation(set(), set(), "subject does or announces the event", "announces"),
    "INVOLVED_IN": Relation(set(), set(), "subject is at the centre of the event", "is involved in"),
    "AFFECTS": Relation(set(), set(), "the event touches object", "affects"),
}
ALL_RELATIONS = RELATIONS | EVENT_RELATIONS
STATUSES = {
    "rumoured": "reported by unnamed sources, considered or in talks",
    "announced": "decided or announced but not finished or not yet in effect",
    "in_effect": "done, released, signed and running, or true now",
    "ended": "cancelled, blocked, stopped, or a person who left",
}
# Types that name the same kind of thing. Articles disagree about the finer label.
GROUP = {"company": "org", "organization": "org", "group": "group", "person": "person", "product": "thing",
         "technology": "thing", "place": "place", "event": "event"}


def allowed(relation: str, subject_type: str, object_type: str) -> bool:
    rule = RELATIONS[relation]

    def ok(kind, kinds):  # A group acts like the companies or organizations it stands for.
        return kind in kinds or kind == "group" and bool(kinds & ORG)
    fits = ok(subject_type, rule.subjects) and ok(object_type, rule.objects)
    if relation == "COMPETES_WITH":
        return fits and GROUP[subject_type] == GROUP[object_type]
    return fits
