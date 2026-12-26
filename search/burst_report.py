"""Check both passes before comparing arrival-to-hit latency and throughput."""
from itertools import batched
import json
from math import ceil, isfinite
from statistics import median
import sys


def summarize(rows):
    order = [(parser, n) for n in (1, 2, 4) for parser in ("python", "blood")]
    if len(rows) != 36:
        raise ValueError("Expected 36 bursts")
    for setting, visit in zip(order + order[::-1], batched(rows, 3), strict=True):
        for row in visit:
            if ((row["parser"], row["workers"]) != setting or len(row["requests"]) != 8
                    or not isfinite(row["elapsed_ms"]) or not row["peak_kib"] > 0):
                raise ValueError("Invalid burst")
            for r in row["requests"]:
                if not 0 <= r["wait_ms"] < r["private_ms"] < r["validated_ms"] <= row["elapsed_ms"]:
                    raise ValueError("Invalid request timing")
    print("parser workers uploads/s by pass | private p50 | validated p50 p95 | peak MiB")
    for parser, n in order:
        group = [r for r in rows if (r["parser"], r["workers"]) == (parser, n)]
        rates = [median(8000 / r["elapsed_ms"] for r in visit) for visit in batched(group, 3)]
        requests = [req for r in group for req in r["requests"]]
        hits = sorted(req["validated_ms"] for req in requests)
        values = [*rates, median(r["private_ms"] for r in requests), median(hits),
                  hits[ceil(.95 * len(hits)) - 1], max(r["peak_kib"] for r in group) / 1024]
        print(parser, n, *(round(v, 2) for v in values))


if __name__ == "__main__":
    summarize(list(map(json.loads, sys.stdin)))
