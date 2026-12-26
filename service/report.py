"""Summarize all twelve paired requests per Gradio configuration."""
import json
from math import isfinite
from statistics import median
import sys


def report(rows):
    results = {}
    for row in rows:
        key = tuple(row[k] for k in ("files", "payload", "read_kib", "parser", "trial"))
        ms = row["elapsed_ms"]
        if key in results or not isfinite(ms) or ms <= 0:
            raise ValueError("Duplicate or invalid observation")
        results[key] = ms
    print("files payload_KiB read_KiB Python_ms Blood_ms Blood_wins median_Python_over_Blood")
    for count, size in ((1, 256), (1, 2048), (32, 2048)):
        for kib in (4, 64):
            py, blood = [[results.pop((count, size * 1024, kib, name, t)) for t in range(12)]
                         for name in ("python", "blood")]
            print(count, size, kib, round(median(py), 2), round(median(blood), 2),
                  sum(b < p for p, b in zip(py, blood)),
                  round(median(p / b for p, b in zip(py, blood)), 3))
    if results:
        raise ValueError("Unexpected observations")


if __name__ == "__main__":
    report(map(json.loads, sys.stdin))
