from datetime import date
import json
import os

import pytest

from newsgraph.ask import find
from newsgraph.collect import article_id, on_topic
from newsgraph.extract import verify
from newsgraph.ontology import RELATIONS
from newsgraph.schema import Article, Extraction, RawEntity, RawFact, Verdict, Verdicts
from newsgraph.store import Store
from newsgraph.text import key, sentences
from newsgraph.wikidata import Wikidata

TEXT = """Nvidia said Borealis Foundry Inc. will make its Quill GPU from March 3.
Lumen Cloud will buy the chips for $2 billion.
The company is run by Ada Wong, who took over last year."""


def article(id="a1", day=date(2026, 12, 20), text=TEXT):
    return Article(id=id, url=f"https://example.invalid/{id}", title="Nvidia picks Borealis", published=day, text=text)


def entity(name, type="company"):
    return RawEntity(name=name, type=type)


def fact(subject, relation, object, evidence=("S1",), **kw):
    kinds = {e.name: e.type for e in ENTITIES}
    return RawFact(**{"subject": subject, "subject_type": kinds.get(subject, "company"), "relation": relation,
                      "object": object, "object_type": kinds.get(object, "company"), "status": "announced", "date_text": "",
                      "amount_text": "", "detail": "", "evidence": list(evidence), **kw})


ENTITIES = [entity("Nvidia"), entity("Borealis Foundry Inc."),
            entity("Lumen Cloud"), entity("Quill GPU", "product"), entity("Ada Wong", "person")]


class Judge:
    def __init__(self, **verdicts):
        self.verdicts = verdicts

    def ask(self, system, user, schema, max_tokens=0, effort=""):
        return Verdicts(verdicts=[Verdict(fact=f["fact"], verdict=self.verdicts.get(f["relation"], "supported"),
                                          status="announced") for f in user["facts"]])


def check(*facts, judge=None):
    return verify(article(), Extraction(facts=list(facts)), judge or Judge())


def test_accepts_a_supported_fact_and_resolves_its_date():
    rows, dropped = check(fact("Borealis Foundry Inc.", "SUPPLIES", "Nvidia", date_text="March 3"))
    assert rows[0]["day"] == "2027-03-03" and not dropped


@pytest.mark.parametrize("bad, reason", [
    (fact("Nvidia", "LEADS", "Lumen Cloud"), "types_do_not_fit"),
    (fact("Nvidia", "SUPPLIES", "Acme"), "name_not_near_evidence"),
    (fact("Nvidia", "SUPPLIES", "a cloud company"), "not_a_name"),
    (fact("Nvidia", "SUPPLIES", "Lumen Cloud", ["S9"]), "unknown_sentence"),
    (fact("Nvidia", "LAUNCHES", "Vega 9", object_type="product"), "name_not_near_evidence"),
    (fact("Nvidia", "SUPPLIES", "Nvidia"), "same_entity"),
])
def test_structural_checks_need_no_model(bad, reason):
    rows, dropped = check(bad)
    assert not rows and dropped == {reason: 1}


def test_the_second_reading_can_reject_a_fact():
    rows, dropped = check(fact("Nvidia", "SUPPLIES", "Borealis Foundry Inc."), judge=Judge(SUPPLIES="reversed"))
    assert not rows and dropped == {"reversed": 1}


def test_amounts_must_be_quoted():
    rows, _ = check(fact("Nvidia", "SUPPLIES", "Lumen Cloud", ["S1", "S2"], amount_text="$2 billion"),
                    fact("Lumen Cloud", "INVESTS_IN", "Nvidia", ["S1", "S2"], amount_text="$9 billion"))
    assert [r["amount"] for r in rows] == ["$2 billion", ""]


def test_names_with_different_spelling_share_a_key():
    assert key("Borealis Foundry Inc.", "org") == key("borealis foundry", "org")
    assert key("Blackwell GPUs", "thing") == key("Blackwell", "thing")
    assert key("CEO Lisa T. Su", "person") == key("Lisa Su", "person")
    assert key("GPT\u20115.5", "thing") == key("GPT-5.5", "thing")
    assert key("GPT-5.5", "thing") == key("GPT 5.5", "thing") != key("GPT-5", "thing")


def test_sentence_ids_and_length_limit():
    numbered = sentences("One is here. Two is here.\nThree is here.", "Title")
    assert list(numbered) == ["H", "S1", "S2", "S3"]
    assert len(sentences("Word word word. " * 500, max_words=30)) == 10


def row(s, r, o, status="announced", **kw):
    return {"subject": s, "relation": r, "object": o, "status": status, "day": None, "amount": "", "detail": "",
            "evidence": ["word " * 40], **kw}


def test_store_merges_articles_and_follows_the_status(tmp_path):
    store = Store(tmp_path, aliases="config/aliases.toml")
    deal = [entity("TSMC"), entity("Nvidia")]
    assert store.add(article("a1"), deal, [row("TSMC", "SUPPLIES", "Nvidia", "rumoured")]) == (1, 0)
    later = [entity("Taiwan Semiconductor Manufacturing Co."), entity("NVIDIA Corp.")]
    assert store.add(article("a2", date(2026, 12, 22)), later,
                     [row("Taiwan Semiconductor Manufacturing Co.", "SUPPLIES", "NVIDIA Corp.", "in_effect")]) == (0, 1)
    assert store.add(article("a2"), later, [row("NVIDIA Corp.", "SUPPLIES", "Taiwan Semiconductor Manufacturing Co.")]) == (0, 0)
    store.save()
    view = Store(tmp_path, aliases="config/aliases.toml").snapshot()
    assert len(view["entities"]) == 2 and len(view["facts"]) == 1
    only = view["facts"][0]
    assert (only["status"], only["sources"]) == ("in_effect", 2)
    assert len(only["history"][0]["quote"].split()) == 26  # 25 words and an ellipsis


def test_symmetric_facts_and_maker_prefixes_do_not_split(tmp_path):
    store = Store(tmp_path, aliases=None)
    store.add(article("a1"), [entity("AMD"), entity("Intel")], [row("AMD", "PARTNERS_WITH", "Intel")])
    store.add(article("a2"), [entity("AMD"), entity("Intel")], [row("Intel", "PARTNERS_WITH", "AMD")])
    store.add(article("a3"), [entity("Nvidia"), entity("Blackwell", "product")], [row("Nvidia", "LAUNCHES", "Blackwell")])
    store.add(article("a4"), [entity("Nvidia"), entity("Nvidia Blackwell GPUs", "product")],
              [row("Nvidia", "LAUNCHES", "Nvidia Blackwell GPUs")])
    assert sorted(len(f["sources"]) for f in store.facts.values()) == [2, 2, 2]


def test_wikidata_links_only_a_matching_business():
    hits = {"search": [{"id": "Q1", "label": "Arm", "description": "part of the body"},
                       {"id": "Q2", "label": "Arm Holdings", "match": {"text": "Arm"}, "description": "British semiconductor company"}]}
    assert Wikidata(fetch=lambda url: json.dumps(hits))("Arm", "company")["qid"] == "Q2"
    assert Wikidata(fetch=lambda url: "{}")("Arm", "company") is None


def test_question_reaches_facts_two_steps_away(tmp_path):
    store = Store(tmp_path, aliases=None)
    store.add(article("a1"), [entity("TSMC"), entity("Nvidia")], [row("TSMC", "SUPPLIES", "Nvidia")])
    store.add(article("a2"), [entity("TSMC"), entity("ASML")], [row("ASML", "SUPPLIES", "TSMC")])
    store.add(article("a3"), [entity("Intel"), entity("Dell")], [row("Intel", "SUPPLIES", "Dell")])
    found = find("Who does Nvidia depend on?", store.snapshot())
    assert [(f["subject"], f["object"]) for f in found] == [("org:tsmc", "org:nvidia"), ("org:asml", "org:tsmc")]


def test_links_are_recognised_after_tracking_is_removed():
    assert article_id("https://A.com/x/?utm=1") == article_id("https://a.com/x")
    assert on_topic("New AI chip", ["ai"]) and not on_topic("He said again", ["ai"])


@pytest.mark.skipif(not os.getenv("NEO4J_TEST_URI"), reason="needs a disposable Neo4j")
def test_neo4j_sync_is_repeatable_and_removes_withdrawn_facts(tmp_path):
    from newsgraph.neo4j_sync import sync
    store = Store(tmp_path, aliases=None)
    store.add(article("a1"), ENTITIES, [
        row("Nvidia", "LAUNCHES", "Quill GPU", "in_effect", day="2026-12-01"), row("Ada Wong", "LEADS", "Lumen Cloud"),
        row("Borealis Foundry Inc.", "SUPPLIES", "Nvidia", amount="$2 billion")])
    for name, sector in (("nvidia", "chip design"), ("borealis-foundry", "foundry")):
        store.entities[f"org:{name}"]["sector"] = sector
    uri = os.environ["NEO4J_TEST_URI"]
    first = sync(store.snapshot(), uri)
    assert first == sync(store.snapshot(), uri)
    assert first["nodes"]["Fact"] == 4 and first["nodes"]["Entity"] == 5 and first["nodes"]["Sector"] == 2
    store.facts.pop(next(iter(store.facts)))
    assert sync(store.snapshot(), uri)["nodes"]["Fact"] == 3


def test_every_relation_reads_as_a_sentence():
    assert all(r.phrase and r.subjects and r.objects for r in RELATIONS.values())


def test_search_keeps_articles_and_drops_posts(monkeypatch):
    from newsgraph import collect
    hits = [{"url": "https://www.reuters.com/a", "title": "Nvidia buys X", "created_at": "2026-12-24T10:00:00Z"},
            {"url": "https://github.com/a/b", "title": "A tool", "created_at": "2026-12-24T10:00:00Z"},
            {"url": None, "title": "Ask HN", "created_at": "2026-12-24T10:00:00Z"}]
    monkeypatch.setattr(collect, "get", lambda *a: json.dumps({"hits": hits}).encode())
    assert [r["publisher"] for r in collect.from_hacker_news("Nvidia", 3)] == ["reuters.com"]


def test_a_wrong_citation_is_repaired_from_the_text():
    rows, _ = check(fact("Nvidia", "LAUNCHES", "Quill GPU", ["S3"]))
    assert "Quill GPU" in rows[0]["evidence"][-1]


@pytest.mark.parametrize("text, expected", [
    ("Vera Rubin", True), ("14A", True), ("GPT-6 Cyber", True), ("AI clouds", False), ("AI-positive approach", False), ("GPT-6", True), ("Qwen4-35B-A3B", True), ("cloud partners", False),
    ("NVMe SSD", False), ("10MW/1,000 MWh battery system", False), ("100-hour threshold", False)])
def test_descriptions_are_not_names(text, expected):
    from newsgraph.extract import is_name
    assert is_name(text) is expected


def test_names_lose_generic_words():
    from newsgraph.extract import tidy
    found = tidy(fact("Meta CEO Mark Zuckerberg", "LAUNCHES", "763‑billion‑parameter V4.1 Flash AI model",
                      subject_type="person", object_type="product"))
    assert (found.subject, found.object) == ("Mark Zuckerberg", "V4.1 Flash")


def test_a_government_and_its_country_are_one_node(tmp_path):
    store = Store(tmp_path)
    names = [("U.S.", "place"), ("Trump administration", "organization"), ("United States", "organization")]
    assert len({store.resolve(entity(n, t), article()) for n, t in names}) == 1


def test_a_product_with_a_named_maker_becomes_a_fact():
    from newsgraph.extract import propose
    from newsgraph.schema import Passage, Product

    class Reader:
        def ask(self, system, user, schema, max_tokens=0, effort=""):
            return Passage(names=["Nvidia"], products=[Product(product="Quill GPU", maker="Nvidia"), Product(product="Other", maker="")],
                           facts=[])
    facts = propose(article(), Reader()).facts
    assert [(f.subject, f.relation, f.object, f.evidence) for f in facts] == [("Quill GPU", "PRODUCT_OF", "Nvidia", ["S1"])]


def test_a_possessive_maker_needs_no_second_reading():
    judge = Judge(PRODUCT_OF="not_stated")
    story = article(text="Lumen Cloud compared it with Nvidia's new Quill GPU.")
    facts = [fact("Quill GPU", "PRODUCT_OF", "Nvidia"), fact("Quill GPU", "PRODUCT_OF", "Lumen Cloud")]
    rows, dropped = verify(story, Extraction(facts=facts), judge)
    assert [r["object"] for r in rows] == ["Nvidia"] and dropped == {"not_stated": 1}


def test_two_step_reading_asks_about_possible_pairs_only():
    from newsgraph.pairs import Answer, Answers, Name, Names, propose
    asked = {}

    class Reader:
        def ask(self, system, user, schema, max_tokens=0, effort=""):
            if schema is Names:
                return Names(names=[Name(name=n, type=t) for n, t in
                                    [("Nvidia", "company"), ("Quill GPU", "product"), ("Ada Wong", "person"), ("Absent Corp", "company")]])
            asked.update(user["pairs"])
            blank = dict(status="in_effect", evidence=["S1"], date_text="", amount_text="", detail="")
            return Answers(answers=[Answer(pair=n, related="Quill" in p and "Nvidia" in p, relation="LAUNCHES", subject="second", **blank)
                                    for n, p in user["pairs"].items()])
    facts = propose(article(), Reader()).facts
    assert not any("Absent" in p or "Ada" in p and "Quill" in p for p in asked.values())
    assert [(f.subject, f.object) for f in facts] == [("Nvidia", "Quill GPU")]


def test_a_launch_also_records_the_maker(tmp_path):
    store = Store(tmp_path)
    store.add(article(), ENTITIES, [row("Nvidia", "LAUNCHES", "Quill GPU")])
    assert {(f["relation"], f["subject"].split(":")[0]) for f in store.facts.values()} == {("LAUNCHES", "org"), ("PRODUCT_OF", "thing")}


def test_combined_reading_asks_only_about_names_without_a_fact(monkeypatch):
    from newsgraph import pairs
    first = Extraction(facts=[fact("Nvidia", "LAUNCHES", "Quill GPU")])
    monkeypatch.setattr(pairs, "one_step", lambda a, c: first)
    asked = []

    class Reader:
        def ask(self, system, user, schema, max_tokens=0, effort=""):
            if schema is pairs.Names:
                return pairs.Names(names=[pairs.Name(name=n, type=t) for n, t in
                                          [("Nvidia", "company"), ("Quill GPU", "product"), ("Lumen Cloud", "company")]])
            asked.extend(user["pairs"].values())
            return pairs.Answers(answers=[])
    assert pairs.combined(article(), Reader()).facts == first.facts
    assert asked and all("Lumen Cloud" in p for p in asked)


def test_described_groups_are_entities_but_vague_words_are_not():
    story = article(text="Microsoft provides computing power to Chinese AI firms. Microsoft also serves customers.")
    good = fact("Microsoft", "SUPPLIES", "Chinese AI firms", object_type="group")
    vague = fact("Microsoft", "SUPPLIES", "customers", ["S2"], object_type="group")
    rows, dropped = verify(story, Extraction(facts=[good, vague]), Judge())
    assert [r["object"] for r in rows] == ["Chinese AI firms"] and dropped == {"not_a_name": 1}


def test_the_second_reading_sees_the_text_around_the_citation():
    seen = {}

    class Reading(Judge):
        def ask(self, system, user, schema, max_tokens=0, effort=""):
            seen.update(user["facts"][0])
            return super().ask(system, user, schema)
    check(fact("Lumen Cloud", "INVESTS_IN", "Nvidia", ["S2"]), judge=Reading())
    assert "Borealis" not in seen["sentences"] and "Borealis" in seen["context"] and "Ada Wong" in seen["context"]


EPIC = """Epic Games has added a clause to its terms banning AI models from using its games as training input.
The change comes into effect in January.
It covers Fortnite and Rocket League."""


class EventReader:
    def __init__(self, title, same=False, verdict="supported"):
        self.title, self.same, self.verdict = title, same, verdict

    def ask(self, system, user, schema, max_tokens=0, effort=""):
        from newsgraph.events import Affected, Event, Events, Same
        if schema is Same:
            return Same(same=self.same)
        if schema is Verdicts:
            return Verdicts(verdicts=[Verdict(fact=1, verdict=self.verdict, status="announced")])
        return Events(events=[Event(actor="Epic Games", actor_type="company", kind="policy change", title=self.title, status="announced",
                                    date_text="", effective_text="January", evidence=["S1"],
                                    affects=[Affected(name="Absent Game", type="product"), Affected(name="Epic Games", type="company")])])


def test_an_event_becomes_a_node_and_repeats_are_merged(tmp_path):
    from newsgraph import events
    store = Store(tmp_path)
    for id, title, same in [("a1", "Bans AI training on its games", False), ("a2", "updates terms to block AI training", True),
                            ("a3", "Raises prices for creators", False)]:
        story = article(id, text=EPIC)
        store.add(story, *events.read(story, EventReader("Epic Games " + title, same), store))
    found = {store.entities[f["object"]]["name"]: len(f["sources"]) for f in store.facts.values()}
    assert found == {"Bans AI training on its games": 2, "Raises prices for creators": 1}
    assert {f["relation"] for f in store.facts.values()} == {"ANNOUNCES"}
    snapshot = store.snapshot()
    assert snapshot["facts"][0]["detail"] == "applies from January" and {e["type"] for e in snapshot["entities"]} == {"company", "event"}


def test_an_unsupported_event_is_dropped():
    from newsgraph import events
    assert events.read(article(text=EPIC), EventReader("Bans AI training on its games", verdict="not_stated")) == ([], [])


def test_an_owner_is_not_recorded_as_a_user():
    rows, dropped = check(fact("Quill GPU", "PRODUCT_OF", "Nvidia"), fact("Nvidia", "USES", "Quill GPU"))
    assert [r["relation"] for r in rows] == ["PRODUCT_OF"] and dropped == {"uses_own_product": 1}


def test_sectors_are_asked_once_per_company(tmp_path):
    from newsgraph.sectors import Row, Rows, classify
    store = Store(tmp_path)
    store.add(article(), ENTITIES, [row("Borealis Foundry Inc.", "SUPPLIES", "Nvidia")])
    asked = []

    class Reader:
        def ask(self, system, user, schema, max_tokens=0, effort=""):
            asked.extend(c["name"] for c in user["companies"])
            return Rows(companies=[Row(name=c["name"], sector="foundry" if "Borealis" in c["name"] else "unknown") for c in reversed(user["companies"])])
    assert classify(store, Reader()) == 1 and classify(store, Reader()) == 0
    assert sorted(asked) == ["Borealis Foundry Inc.", "Nvidia"]
    assert {e["sector"] for e in store.snapshot()["entities"]} == {"foundry", None}


def test_a_surname_joins_the_only_person_who_has_it(tmp_path):
    store = Store(tmp_path)
    people = [entity(n, "person") for n in ("Nadella", "Satya Nadella", "Jensen Huang", "Alice Huang", "Huang")] + [entity("Microsoft")]
    store.add(article(), people, [row(p.name, "LEADS", "Microsoft") for p in people[:-1]])
    assert sorted(e["name"] for e in store.entities.values() if e["group"] == "person") == ["Alice Huang", "Huang", "Jensen Huang", "Satya Nadella"]


def test_an_impossible_direction_is_turned_round():
    rows, _ = check(fact("Lumen Cloud", "LEADS", "Ada Wong", ["S3"]))
    assert (rows[0]["subject"], rows[0]["object"]) == ("Ada Wong", "Lumen Cloud")


def test_the_daily_run_without_a_key_stops_quietly(tmp_path, monkeypatch, capsys):
    import sys
    from newsgraph import cli
    for name in ("LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(sys, "argv", ["newsgraph", "update", "--data", str(tmp_path)])
    cli.main()
    assert "GROQ_API_KEY is not set" in capsys.readouterr().out and not list(tmp_path.iterdir())


def test_a_truncated_answer_is_asked_once_more(monkeypatch):
    import io
    from newsgraph import llm
    from newsgraph.events import Same
    seeds = []

    def server(request, timeout):
        body = json.loads(request.data)
        seeds.append(body["seed"])
        done = body["seed"] == 8
        return io.BytesIO(json.dumps({"choices": [{"finish_reason": "stop" if done else "length",
                                                   "message": {"content": '{"same": true}'}}]}).encode())
    monkeypatch.setattr(llm, "urlopen", server)
    assert llm.Client(model="m", base_url="http://localhost").ask("", "", Same).same and seeds == [7, 8]


def test_a_company_with_and_without_ai_in_its_name_is_one_node(tmp_path):
    store = Store(tmp_path)
    assert len({store.resolve(entity(n), article()) for n in ("Mistral AI", "Mistral", "Mistral.ai")}) == 1
    assert store.resolve(entity("Loyal AI"), article()) != store.resolve(entity("Scale AI"), article())


def test_invalid_json_is_asked_again_in_another_way(monkeypatch):
    import io
    from urllib.error import HTTPError
    from newsgraph import llm
    from newsgraph.schema import Extraction
    sent, answers = [], [429, 400, 400, '{"facts": []}']

    def reply(request, timeout):
        sent.append(json.loads(request.data))
        answer = answers[len(sent) - 1]
        if isinstance(answer, int):
            raise HTTPError("", answer, "", {}, None)
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": answer}}]}).encode())
    monkeypatch.setattr(llm, "urlopen", reply)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    assert llm.Client(key="x").ask("s", "u", Extraction).facts == []
    assert [b["seed"] for b in sent] == [7, 7, 8, 9]


def test_a_fact_a_person_removed_leaves_and_stays_out(tmp_path):
    rows = [{"subject": "Quill GPU", "relation": "PRODUCT_OF", "object": "Nvidia", "status": "in_effect", "day": None,
             "amount": "", "detail": "", "evidence": ["Nvidia said so."]},
            {"subject": "Lumen Cloud", "relation": "USES", "object": "Quill GPU", "status": "in_effect", "day": None,
             "amount": "", "detail": "", "evidence": ["Lumen uses it."]}]
    store = Store(tmp_path, aliases=None, removed=None)
    store.add(article(), ENTITIES, rows)
    store.save()
    wrong = next(f for f in store.facts.values() if f["relation"] == "PRODUCT_OF")
    listed = tmp_path / "removed.toml"
    listed.write_text(f'[[fact]]\nsubject = "{wrong["subject"]}"\nrelation = "PRODUCT_OF"\nobject = "{wrong["object"]}"\n')
    store = Store(tmp_path, aliases=None, removed=listed)
    assert [f["relation"] for f in store.facts.values()] == ["USES"]
    assert store.add(article("a2"), ENTITIES, rows) == (0, 1)
    assert [f["relation"] for f in store.facts.values()] == ["USES"]


def backfill_file(tmp_path, **changes):
    row = {"subject": "Nvidia", "relation": "SUPPLIES", "object": "Lumen Cloud", "status": "announced", "quote": "Nvidia supplies Lumen"}
    path = tmp_path / "old.json"
    path.write_text(json.dumps({"reader": "test", "types": {"Nvidia": "company", "Lumen Cloud": "company"},
                                "sectors": {"Nvidia": "chip design"},
                                "articles": [{"url": "https://example.invalid/old?x=1", "title": "Old", "publisher": "P",
                                              "published": "2026-02-01", "facts": [row | changes]}]}), encoding="utf8")
    return path


def test_backfill_adds_older_news_once(tmp_path):
    from newsgraph.backfill import load
    store = Store(tmp_path / "data", aliases=None)
    store.add(article(), [entity("Nvidia"), entity("Lumen Cloud")],
              [{"subject": "Nvidia", "relation": "SUPPLIES", "object": "Lumen Cloud", "status": "in_effect", "day": None,
                "amount": "", "detail": "", "evidence": ["new"]}])
    path = backfill_file(tmp_path)
    assert load(path, store) == {"articles": 1, "new_facts": 0, "confirmed_facts": 1}
    assert load(path, store)["articles"] == 0
    only = store.snapshot()["facts"][0]
    assert only["status"] == "in_effect" and only["first_seen"] == "2026-02-01"  # The newest report still decides.
    assert store.entities["org:nvidia"]["first_seen"] == "2026-02-01" and store.entities["org:nvidia"]["sector"] == "chip design"


def test_backfill_refuses_a_file_with_a_wrong_fact(tmp_path):
    from newsgraph.backfill import load
    store = Store(tmp_path / "data", aliases=None)
    with pytest.raises(ValueError, match="types do not fit"):
        load(backfill_file(tmp_path, relation="LEADS"), store)
    assert not store.articles
