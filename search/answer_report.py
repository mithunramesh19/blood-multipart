"""Validate both answer passes before reporting paired latency in milliseconds."""
from itertools import batched
import json
from math import isclose, isfinite
from statistics import median
import sys

from search.heldout import corpus

TIMERS = ("upload_ms", "index_ms", "reader_ms", "total_ms")
FIELDS = {"pass_no", "parser", "id", "doc", "offset", "length", "correct", *TIMERS}


def validate(row, docs, case, number, parser):
    if (not isinstance(row, dict) or row.keys() != FIELDS or
            any(type(row[k]) is not int for k in ("pass_no", "doc", "offset", "length")) or
            (row["pass_no"], row["parser"], row["id"]) != (number, parser, case["id"])):
        raise ValueError(f"Expected pass {number} {parser} for {case['id']}")
    doc, start, length = row["doc"], row["offset"], row["length"]
    if not (0 <= doc < len(docs) and 0 <= start < start + length <= len(docs[doc])):
        raise ValueError("Invalid source span")
    text = docs[doc][start:start + length]
    correct = doc == case["doc"] and (start, text) in case["gold"]
    if row["correct"] is not correct:
        raise ValueError("Score disagrees with cited evidence")
    *stages, total = [row[k] for k in TIMERS]
    if (not all(type(t) in (int, float) and isfinite(t) and t > 0 for t in (*stages, total))
            or not isclose(sum(stages), total)):
        raise ValueError("Invalid answer timing")
    return doc, start, length


def summarize(rows):
    docs, cases = corpus()
    selected = [c for c in cases if c["fold"] == "test"][::4]
    if len(selected) != 24 or len({c["id"] for c in selected}) != 24 or len(rows) != 96:
        raise ValueError("Expected two passes over 24 pairs")
    # Reversing the second pass restores question order and puts Python first.
    passes = (rows[:48], rows[48:][::-1])
    predictions = {}
    for number, pairs in enumerate(passes, 1):
        for case, pair in zip(selected, batched(pairs, 2), strict=True):
            for parser, row in zip(("python", "blood"), pair, strict=True):
                span = validate(row, docs, case, number, parser)
                if predictions.setdefault(case["id"], span) != span:
                    raise ValueError(f"Different predictions for {case['id']}")

    print("pass group pairs python_ms blood_ms median_python/blood blood_wins "
          "python_upload_ms python_index_ms python_reader_ms blood_upload_ms blood_index_ms blood_reader_ms")
    for number, pairs in enumerate(passes, 1):
        for label, correct in (("success", True), ("all", None), ("miss", False)):
            group = [(a, b) for a, b in batched(pairs, 2) if correct is None or a["correct"] is correct]
            if not group:
                print(number, label, 0, *["-"] * 10)
                continue
            ratios = [a["total_ms"] / b["total_ms"] for a, b in group]
            totals = [median(p[i]["total_ms"] for p in group) for i in (0, 1)]
            stages = [median(p[i][key] for p in group) for i in (0, 1) for key in TIMERS[:-1]]
            print(number, label, len(group), *(round(v, 4) for v in [*totals, median(ratios)]),
                  sum(r > 1 for r in ratios), *(round(v, 4) for v in stages))


if __name__ == "__main__":
    summarize(list(map(json.loads, sys.stdin)))
