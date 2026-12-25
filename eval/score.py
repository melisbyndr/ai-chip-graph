"""Score a run against labelled articles.

    python eval/score.py eval/gold_test.json private/run.jsonl [eval/judgements.json]

Recall: share of required labelled facts that the run accepted.
Precision: share of accepted facts that are right. A fact found in the labels is right;
every other accepted fact needs a verdict in the judgements file.
"""
import json
import sys
from pathlib import Path

from newsgraph.ontology import RELATIONS
from newsgraph.text import key


def norm(name):
    return {key(name, "thing"), key(name, "org"), key(name, "person")}


def same(fact, gold):
    def one(name, options):
        return any(norm(name) & norm(o) for o in options)
    # The labels were written when LAUNCHES also covered "X is a product of Y".
    if fact["relation"] == "PRODUCT_OF":
        fact = {**fact, "relation": "LAUNCHES", "subject": fact["object"], "object": fact["subject"]}
    if fact["relation"] not in gold["relation"]:
        return False
    straight = one(fact["subject"], gold["subject"]) and one(fact["object"], gold["object"])
    return straight or RELATIONS[fact["relation"]].symmetric and one(fact["object"], gold["subject"]) and one(fact["subject"], gold["object"])


def tag(article, fact):
    return f"{article}|{fact['subject']}|{fact['relation']}|{fact['object']}"


def main():
    gold = json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))["articles"]
    runs = {}
    for line in Path(sys.argv[2]).read_text(encoding="utf8").splitlines():
        row = json.loads(line)
        runs[row["article"]["id"]] = row
    verdicts = json.loads(Path(sys.argv[3]).read_text(encoding="utf8")) if len(sys.argv) > 3 else {}
    stages = {"proposed": lambda r: r["extraction"]["facts"], "accepted": lambda r: r["facts"]}
    for stage, facts_of in stages.items():
        right = wrong = open_ = found = needed = 0
        for article, labels in gold.items():
            facts = facts_of(runs[article]) if article in runs else []
            needed += sum(g["required"] for g in labels)
            found += sum(any(same(f, g) for f in facts) for g in labels if g["required"])
            for fact in facts:
                verdict = True if any(same(fact, g) for g in labels) else verdicts.get(tag(article, fact))
                if verdict is None:
                    open_ += 1
                    if stage == "accepted" or len(sys.argv) <= 3:
                        print("  to judge:", tag(article, fact), "|", fact["detail"], "|", fact["status"])
                right += verdict is True
                wrong += verdict is False
        judged = right + wrong
        print(f"{stage:9} recall {found}/{needed} = {found / needed:.3f}   precision "
              + (f"{right}/{judged} = {right / judged:.3f}" if judged else "-") + (f"   not judged {open_}" if open_ else ""))


if __name__ == "__main__":
    main()
