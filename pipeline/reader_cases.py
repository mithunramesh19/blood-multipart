"""Frozen questions and paired control inputs. No predictions or threshold fitting."""
from hashlib import sha256
import json
import os
from pathlib import Path

from pipeline.unanswerable import impossible, source_passages
from pipeline.unseen import cohort
from search.heldout import corpus


def fingerprint(cases):
    return sha256("\n".join(c["id"] for c in cases).encode()).hexdigest()


def fresh():
    docs, all_cases = cohort(slice(None))
    _, previous = cohort(slice(6))
    _, dev = corpus(sample=slice(None))

    def normalize(case):
        return " ".join(case["question"].casefold().split())

    seen = {normalize(c) for c in previous + dev}
    known = {c["id"] for c in previous + dev}
    articles = json.loads((Path(os.environ["QA_DIR"]) / "new-wiki.json").read_bytes())["data"]
    selected = []
    start = 0
    for article in articles:
        end = start + sum(len(p["qas"]) for p in article["paragraphs"])
        kept = 0
        for case in all_cases[start + 6:end]:
            if case["id"] in known or normalize(case) in seen:
                continue
            seen.add(normalize(case))
            known.add(case["id"])
            selected.append(case)
            kept += 1
            if kept == 2:
                break
        start = end
    if fingerprint(selected) != "5afe546021c594e0032f96d43745c1933a0f808b715bad29902c0e1417c99947":
        raise ValueError("Unexpected answerable cohort")
    return docs, selected


def groups():
    docs, questions = fresh()
    yield "answerable", docs, questions
    _, negatives = impossible()
    original = source_passages()
    if fingerprint(negatives) != "3de23342c64c7976f4a13cb8ac1e005232269f10b41043ba272777b49692bf9f":
        raise ValueError("Unexpected no-answer cohort")
    for case in negatives:
        # The official label applies only to this paragraph.
        yield "impossible", [original[case["id"]][2]], [case]
    for keep in (0, 1):
        text = docs[keep].casefold()
        subset = [c for c in questions if c["doc"] != keep
                  and all(t.casefold() not in text for _, t in c["gold"])]
        yield "removed", [docs[keep]], subset


if __name__ == "__main__":
    for name, docs, cases in groups():
        print(json.dumps(dict(group=name, document_bytes=[len(d.encode()) for d in docs],
                              ids=[c["id"] for c in cases], digest=fingerprint(cases))))
