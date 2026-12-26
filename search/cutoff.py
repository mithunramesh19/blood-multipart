"""Frozen reader trial on the 72 test questions excluded from upload timing."""
import argparse
from contextlib import closing
import json
from math import isfinite
from statistics import median
import sys
from time import perf_counter

from search.answer import validate_citation
from search.heldout import corpus
from search.ranking import Ranking, rank
from search.reader import Reader


def selected(cases):
    test = [c for c in cases if c["fold"] == "test"]
    if len(test) != 96 or len({c["id"] for c in test}) != 96:
        raise ValueError("Expected 96 distinct test questions")
    return [c for i, c in enumerate(test) if i % 4]


def score(case, hits, prediction, ms):
    doc, offset, text = prediction
    return dict(id=case["id"], k=len(hits), doc=doc, offset=offset, length=len(text),
                evidence=rank(case, hits) is not None,
                correct=doc == case["doc"] and (offset, text) in case["gold"], ms=ms)


def measure(reader, docs, case, hits):
    start = perf_counter()
    prediction = reader.answer(case["question"], hits)
    if prediction is None:
        raise ValueError("No reader output")
    validate_citation(docs, hits, prediction)
    ms = (perf_counter() - start) * 1000
    return score(case, hits, prediction, ms)


def validate(row, docs, case, hits):
    if any(type(row.get(k)) is not int for k in ("k", "doc", "offset", "length")):
        raise ValueError("Expected integer cutoff and citation")
    doc, start, size = row["doc"], row["offset"], row["length"]
    if not (0 <= doc < len(docs) and 0 <= start < start + size <= len(docs[doc])):
        raise ValueError("Invalid citation")
    prediction = doc, start, docs[doc][start:start + size]
    validate_citation(docs, hits, prediction)
    ms = row.get("ms")
    if type(ms) not in (float, int) or not isfinite(ms) or ms <= 0:
        raise ValueError("Invalid reader timing")
    if (any(type(row.get(k)) is not bool for k in ("correct", "evidence"))
            or row != score(case, hits, prediction, ms)):
        raise ValueError("Inconsistent result")


def report(pairs):
    matched = [(a, b) for a, b in pairs if a["correct"] and b["correct"]]
    wins = sum(b["correct"] and not a["correct"] for a, b in pairs)
    losses = sum(a["correct"] and not b["correct"] for a, b in pairs)
    print("pairs", len(pairs), "both correct", len(matched), "top3 wins", wins,
          "losses", losses, "both wrong", len(pairs) - len(matched) - wins - losses)
    print("k evidence correct median_ms matched_correct_median_ms")
    for i, k in enumerate((1, 3)):
        rows = [p[i] for p in pairs]
        print(k, sum(r["evidence"] for r in rows), sum(r["correct"] for r in rows),
              round(median(r["ms"] for r in rows), 3),
              round(median(p[i]["ms"] for p in matched), 3) if matched else "-")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true")
    reporting = parser.parse_args().report
    docs, cases = corpus()
    questions = selected(cases)
    saved = iter(map(json.loads, sys.stdin))
    pairs = []
    with closing(Ranking(docs, "both")) as index:
        if not reporting:
            reader = Reader()
            warm = index.results(cases[0]["question"])["bm25"]
            for k in (1, 3):
                measure(reader, docs, cases[0], warm[:k])
        for i, case in enumerate(questions):
            hits = index.results(case["question"])["bm25"]
            if len(hits) != 3:
                raise ValueError("Expected three retrieved passages")
            pair = {}
            for k in ((1, 3) if i % 2 == 0 else (3, 1)):
                if reporting:
                    row = next(saved, None)
                    if not isinstance(row, dict):
                        raise ValueError("Missing result")
                    validate(row, docs, case, hits[:k])
                else:
                    row = measure(reader, docs, case, hits[:k])
                    print(json.dumps(row), flush=True)
                pair[k] = row
            if pair[1]["evidence"] and not pair[3]["evidence"]:
                raise ValueError("Evidence coverage decreased")
            pairs.append((pair[1], pair[3]))
    if reporting:
        if any(True for _ in saved):
            raise ValueError("Unexpected extra result")
        report(pairs)


if __name__ == "__main__":
    main()
