"""Verify installed SDK postings and ordered BM25 parity on 48 SQuADShifts questions."""
from itertools import product
import json
import re
from statistics import median
from time import perf_counter_ns as clock

from blood_ingest import Index
from pipeline.unseen import cohort


def rank(case, hits):
    for i, (doc, offset, passage) in enumerate(hits, 1):
        if doc == case["doc"] and any(start >= offset and passage.startswith(text, start - offset)
                                      for start, text in case["gold"]):
            return i
    return None


def measure():
    docs, cases = cohort()
    if len(cases) != 48 or len({c["id"] for c in cases}) != 48:
        raise ValueError("Expected 48 distinct questions")

    with Index(docs, splitter="python") as oracle:
        rows = oracle.rows
        expected = [oracle.search(c["question"]) for c in cases]
    postings = {}
    for i, (_, _, body) in enumerate(rows):
        for term in dict.fromkeys(re.findall(r"\w+", body.casefold())):
            postings.setdefault(term, []).append(i)
    arms = list(product(("python", "blood"), ("sqlite", "python", "blood")))
    for trial, order in enumerate((arms, arms[::-1])):
        for engine, ranker in order:
            start = clock()
            with Index(docs, splitter="blood", encoder=engine, postings=engine, ranker=ranker) as index:
                build_ms = (clock() - start) / 1e6
                if index.rows != rows:
                    raise ValueError("Different passage text, position or order")
                for term, ids in postings.items():
                    if index.lookup(term) != ids:
                        raise ValueError(f"Exact term diverged: {term!r}")
                results = []
                for case, control in zip(cases, expected, strict=True):
                    start = clock()
                    actual = index.search(case["question"])
                    elapsed = (clock() - start) / 1e6
                    if actual != control:
                        raise ValueError(f"Top three diverged: {engine} {ranker} {case['id']}")
                    results.append(dict(id=case["id"], hits=[[d, a] for d, a, _ in actual],
                                        rank=rank(case, actual), query_ms=elapsed))
                yield dict(trial=trial, postings=engine, ranker=ranker, passages=len(rows),
                           terms=len(postings), build_ms=build_ms,
                           median_ms=median(r["query_ms"] for r in results),
                           top3=sum(r["rank"] is not None for r in results), results=results)


if __name__ == "__main__":
    for row in measure():
        print(json.dumps(row), flush=True)
