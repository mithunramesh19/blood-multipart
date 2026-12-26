"""Read the eight five-sample visits from search/run.sh on stdin."""
from itertools import batched
import json
from math import isfinite
from statistics import median
import sys


def summarize(rows):
    order = "python blood blood python python blood blood python".split()
    if len(rows) != 40:
        raise ValueError("Expected 40 verified samples")
    if rows[0]["parser"] == "blood":
        order = ["blood" if name == "python" else "python" for name in order]
    for parser, visit in zip(order, batched(rows, 5), strict=True):
        for r in visit:
            if (r["parser"] != parser or r["first_bytes"] != 327680 or
                    r["body_bytes"] != 2359463 or not isfinite(r["searchable_ms"]) or
                    not 0 < r["part_ms"] < r["private_ms"] < r["searchable_ms"]):
                raise ValueError(f"Invalid visit for {parser}")
    for parser in ("python", "blood"):
        for key in ("part_ms", "private_ms", "searchable_ms"):
            times = [r[key] for r in rows if r["parser"] == parser]
            visits = [round(median(group), 3) for group in batched(times, 5)]
            print(parser, key, "median", round(median(times), 3),
                  "p95", round(sorted(times)[18], 3), "visit medians", visits)


if __name__ == "__main__":
    summarize(list(map(json.loads, sys.stdin)))
