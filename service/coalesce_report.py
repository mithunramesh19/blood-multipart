"""Report paired timings for fixed 4 KiB input with or without grouping."""
import json
from math import isfinite
from statistics import median
import sys


def report(rows):
    if len(rows) != 144 or any(r["read_kib"] != 4 or type(r["grouped"]) is not bool
                               or not isfinite(r["elapsed_ms"]) or r["elapsed_ms"] <= 0
                               for r in rows):
        raise ValueError("Invalid group measurements")
    print("files payload_KiB parser direct_ms grouped_ms median_speedup grouped_wins")
    for files, size in ((1, 256), (1, 2048), (32, 2048)):
        for parser in ("python", "blood"):
            pairs = []
            for trial in range(12):
                pair = {r["grouped"]: r["elapsed_ms"] for r in rows
                        if (r["files"], r["payload"], r["parser"], r["trial"]) ==
                        (files, size * 1024, parser, trial)}
                if len(pair) != 2:
                    raise ValueError("Missing paired observation")
                pairs.append((pair[False], pair[True]))
            direct, grouped = zip(*pairs)
            print(files, size, parser, round(median(direct), 2), round(median(grouped), 2),
                  round(median(a / b for a, b in pairs), 2), sum(a > b for a, b in pairs))


if __name__ == "__main__":
    report(list(map(json.loads, sys.stdin)))
