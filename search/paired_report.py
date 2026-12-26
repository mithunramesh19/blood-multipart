"""Compare adjacent bursts with the same worker limit and parser."""
from itertools import batched
import json
from statistics import median
import sys

from search.burst_report import summarize


def paired(rows):
    if len(rows) != 72:
        raise ValueError("Expected 36 scanner pairs")
    base, fast = [], []
    for i, (first, second) in enumerate(batched(rows, 2)):
        if (i % 3 == 1) != (i >= 18):
            first, second = second, first
        if (first["scanner"], second["scanner"]) != ("word_spans", "passages"):
            raise ValueError("Unexpected scanner order")
        base.append(first)
        fast.append(second)
    for group in (base, fast):
        print(group[0]["scanner"])
        summarize(group)
    print("parser slots median speed ratio | faster bursts out of six")
    for parser in ("python", "blood"):
        for n in (1, 2, 4):
            ratios = [a["elapsed_ms"] / b["elapsed_ms"] for a, b in zip(base, fast)
                      if (a["parser"], a["workers"]) == (parser, n)]
            print(parser, n, round(median(ratios), 3), sum(r > 1 for r in ratios))


if __name__ == "__main__":
    paired(list(map(json.loads, sys.stdin)))
