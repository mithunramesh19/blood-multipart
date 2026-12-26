"""Choose one or three passages before inference, using only FTS5 scores."""
import argparse
from contextlib import closing
import json
from math import ceil
from statistics import mean, median
import sys

from search.cutoff import measure, validate
from search.heldout import corpus
from search.lexical import retrieve
from search.ranking import Ranking
from search.reader import Reader


def margin(scores):
    # SQLite returns negative BM25 values, with the strongest match first.
    first, second, _ = scores
    return (second - first) / -first


def width(scores, threshold):
    return 1 if margin(scores) > threshold else 3


def passages(index, case):
    rows = retrieve(index.db, case["question"], 3, with_scores=True)
    return [row[:3] for row in rows], [row[3] for row in rows]


def trial(reader, docs, index, threshold, cases):
    policies = ["one", "three", "adaptive"]
    for i, case in enumerate(cases):
        hits, scores = passages(index, case)
        widths = dict(one=1, three=3, adaptive=width(scores, threshold))
        result = {}
        for policy in policies[i % 3:] + policies[:i % 3]:
            result[policy] = measure(reader, docs, case, hits[:widths[policy]])
        print(json.dumps(result), flush=True)


def check(result, docs, case, hits, scores, threshold):
    choice = width(scores, threshold)
    if set(result) != {"one", "three", "adaptive"}:
        raise ValueError("Expected one, three and adaptive results")
    validate(result["one"], docs, case, hits[:1])
    validate(result["three"], docs, case, hits)
    adaptive = result["adaptive"]
    validate(adaptive, docs, case, hits[:choice])
    control = result["one" if choice == 1 else "three"]
    if any(adaptive[key] != control[key] for key in ("doc", "offset", "length")):
        raise ValueError("Adaptive citation differs from the chosen control")


def report(docs, index, threshold, cases, rows):
    results = []
    for case, result in zip(cases, rows, strict=True):
        hits, scores = passages(index, case)
        check(result, docs, case, hits, scores, threshold)
        results.append(result)
    print("threshold", round(threshold, 5), "questions", len(results))
    shared = [r for r in results if all(row["correct"] for row in r.values())]
    print("shared successes", len(shared))
    print("policy narrow evidence correct median_ms mean_ms p95_ms shared_median_ms")
    for policy in ("one", "three", "adaptive"):
        runs = [r[policy] for r in results]
        times = [r["ms"] for r in runs]
        print(policy, sum(r["k"] == 1 for r in runs),
              sum(r["evidence"] for r in runs), sum(r["correct"] for r in runs),
              round(median(times), 2), round(mean(times), 2),
              round(sorted(times)[ceil(0.95 * len(times)) - 1], 2),
              round(median(r[policy]["ms"] for r in shared), 2) if shared else "-")
    delta = [r["adaptive"]["correct"] - r["three"]["correct"] for r in results]
    print("adaptive vs three wins", delta.count(1), "losses", delta.count(-1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true")
    reporting = parser.parse_args().report
    docs, original = corpus()
    dev = [c for c in original if c["fold"] == "dev"]
    _, fresh = corpus(sample=slice(4, 12))
    cases = [c for c in fresh if c["fold"] == "test"]
    with closing(Ranking(docs, "both")) as index:
        threshold = median(margin(passages(index, c)[1]) for c in dev)
        if reporting:
            report(docs, index, threshold, cases, map(json.loads, sys.stdin))
        else:
            reader = Reader()
            hits, _ = passages(index, dev[0])
            for k in (1, 3):
                measure(reader, docs, dev[0], hits[:k])
            trial(reader, docs, index, threshold, cases)


if __name__ == "__main__":
    main()
