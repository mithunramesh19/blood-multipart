"""Validate the frozen SQuAD retrieval runs without rerunning the models."""
import argparse
import json
from pathlib import Path

from search.heldout import corpus

# Counts and tie order for the frozen 128-word development protocol.
PASSAGES = {"fixed": 1984, "overlap": 2645, "heading": 2007, "both": 2650}
SETTINGS = [(layout, method) for layout in PASSAGES for method in ("bm25", "vector", "fusion")]


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def read(path):
    return [json.loads(line, object_pairs_hook=unique) for line in path.read_text().splitlines()]


def check(rows, fold, ids):
    if len(rows) != len(SETTINGS) or len(ids) != 96:
        raise ValueError(f"Expected 12 settings and 96 questions for {fold}")
    for (layout, method), row in zip(SETTINGS, rows, strict=True):
        if (row.get("fold"), row.get("layout"), row.get("method")) != (fold, layout, method):
            raise ValueError(f"Expected {fold} {layout} {method}")
        ranks = row.get("ranks")
        if not isinstance(ranks, dict) or ranks.keys() != ids:
            raise ValueError(f"Wrong question IDs for {fold}")
        values = [v for v in ranks.values() if v is not None]
        if any(type(v) is not int or not 1 <= v <= 3 for v in values):
            raise ValueError("Expected ranks 1–3 or null")
        counts = dict(top1=values.count(1), top3=len(values), passages=PASSAGES[layout])
        for key, expected in counts.items():
            if type(row.get(key)) is not int or row[key] != expected:
                raise ValueError(f"Incorrect {key} for {fold} {layout} {method}")


def winner(rows):
    best = max(rows, key=lambda r: (r["top3"], r["top1"], -r["passages"]))
    return best["layout"], best["method"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dev", type=Path)
    parser.add_argument("test", type=Path)
    args = parser.parse_args()
    _, cases = corpus()
    dev = read(args.dev)
    check(dev, "dev", {c["id"] for c in cases if c["fold"] == "dev"})
    chosen = winner(dev)
    if chosen != ("both", "bm25"):
        raise ValueError("Development winner differs from HELDOUT.md")
    test = read(args.test)
    check(test, "test", {c["id"] for c in cases if c["fold"] == "test"})
    print("layout method dev@1 dev@3 test@1 test@3 (out of 96)")
    for setting, d, t in zip(SETTINGS, dev, test, strict=True):
        print(*setting, d["top1"], d["top3"], t["top1"], t["top3"],
              "selected" if setting == chosen else "")


if __name__ == "__main__":
    main()
