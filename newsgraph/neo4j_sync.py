"""Bring Neo4j in line with the JSON files. Running it twice changes nothing."""
from __future__ import annotations

from .ontology import ENTITY_TYPES, ALL_RELATIONS

LABEL = {t: t.capitalize() for t in (*ENTITY_TYPES, "event")}
SETUP = ["CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (n:Entity) REQUIRE n.id IS UNIQUE",
         "CREATE CONSTRAINT article_id IF NOT EXISTS FOR (n:Article) REQUIRE n.id IS UNIQUE",
         "CREATE CONSTRAINT fact_id IF NOT EXISTS FOR (n:Fact) REQUIRE n.id IS UNIQUE",
         "CREATE CONSTRAINT sector_name IF NOT EXISTS FOR (n:Sector) REQUIRE n.name IS UNIQUE",
         "CREATE FULLTEXT INDEX entity_names IF NOT EXISTS FOR (n:Entity) ON EACH [n.name, n.search]"]
ENTITIES = """UNWIND $rows AS row MERGE (n:Entity {id: row.id})
SET n.name = row.name, n.type = row.type, n.description = row.description, n.wikidata = row.qid,
    n.aliases = row.aliases, n.search = row.search"""
ARTICLES = """UNWIND $rows AS row MERGE (a:Article {id: row.id})
SET a.url = row.url, a.title = row.title, a.publisher = row.publisher, a.published = date(row.published)"""
FACTS = """UNWIND $rows AS row
MATCH (s:Entity {id: row.subject}), (o:Entity {id: row.object})
MERGE (f:Fact {id: row.id})
SET f.relation = row.relation, f.status = row.status, f.day = date(row.day), f.amount = row.amount,
    f.detail = row.detail, f.first_seen = date(row.first_seen), f.last_seen = date(row.last_seen), f.sources = row.sources
MERGE (f)-[:SUBJECT]->(s) MERGE (f)-[:OBJECT]->(o)
WITH f, row UNWIND row.history AS h
MATCH (a:Article {id: h.article})
MERGE (f)-[r:STATED_IN]->(a) SET r.quote = h.quote, r.status = h.status"""


def edge(relation: str) -> str:  # Relation names come from the ontology, never from article text.
    return f"""UNWIND $rows AS row
MATCH (s:Entity {{id: row.subject}}), (o:Entity {{id: row.object}})
MERGE (s)-[r:{relation} {{fact: row.id}}]->(o)
SET r.status = row.status, r.day = date(row.day), r.amount = row.amount, r.detail = row.detail,
    r.sources = row.sources, r.last_seen = date(row.last_seen)"""


def sync(snapshot: dict, uri: str, user: str = "", password: str = "", database: str | None = None) -> dict:
    from neo4j import GraphDatabase
    entities = [{**e, "search": " ".join(e["aliases"])} for e in snapshot["entities"]]
    articles = [{"id": a, **row} for a, row in snapshot["articles"].items()]
    facts = snapshot["facts"]

    def load(tx):
        def run(query, rows):
            for i in range(0, len(rows), 500):
                tx.run(query, rows=rows[i:i + 500]).consume()
        run(ENTITIES, entities)
        for kind, label in LABEL.items():
            others = ":".join(sorted(set(LABEL.values()) - {label}))
            run(f"UNWIND $rows AS row MATCH (n:Entity {{id: row.id}}) REMOVE n:{others} SET n:{label}",
                [{"id": e["id"]} for e in entities if e["type"] == kind])
        run("UNWIND $rows AS row MATCH (n:Entity {id: row.id}) OPTIONAL MATCH (n)-[old:IN_SECTOR]->(x) "
            "WHERE x.name <> row.sector DELETE old", [e for e in entities if e["sector"]])
        run("UNWIND $rows AS row MATCH (n:Entity {id: row.id}) MERGE (s:Sector {name: row.sector}) MERGE (n)-[:IN_SECTOR]->(s)",
            [e for e in entities if e["sector"]])
        run(ARTICLES, articles)
        run(FACTS, facts)
        for relation in ALL_RELATIONS:
            run(edge(relation), [f for f in facts if f["relation"] == relation])
        # Remove what the files no longer contain.
        tx.run("MATCH (f:Fact) WHERE NOT f.id IN $ids DETACH DELETE f", ids=[f["id"] for f in facts]).consume()
        tx.run("MATCH (:Entity)-[r]->(:Entity) WHERE NOT r.fact IN $ids DELETE r", ids=[f["id"] for f in facts]).consume()
        tx.run("MATCH (n:Entity) WHERE NOT n.id IN $ids DETACH DELETE n", ids=[e["id"] for e in entities]).consume()
        tx.run("MATCH (a:Article) WHERE NOT a.id IN $ids DETACH DELETE a", ids=[a["id"] for a in articles]).consume()
        tx.run("MATCH (s:Sector) WHERE NOT (s)<--() DELETE s").consume()
        nodes = {r["label"]: r["n"] for r in tx.run(
            "MATCH (n) UNWIND labels(n) AS label RETURN label, count(*) AS n ORDER BY label")}
        edges = tx.run("MATCH ()-[r]->() RETURN count(r) AS n").single()["n"]
        return {"nodes": nodes, "relationships": edges}

    with GraphDatabase.driver(uri, auth=(user, password) if user else None) as driver:
        for statement in SETUP:
            driver.execute_query(statement, database_=database)
        with driver.session(database=database) as session:
            return session.execute_write(load)
