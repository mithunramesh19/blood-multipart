"""Check every measurement before reporting candidate wins by input shape."""
from itertools import product
import json
from math import isfinite
from statistics import median
import sys

ENGINES = ("python", "baseline", "state", "counter")


def validate(rows):
    settings = product((16, 1024), (3, 64), (False, True), (1024, 16384))
    for row, setting in zip(rows, settings, strict=True):
        if tuple(row[k] for k in ("kib", "boundary", "near", "read")) != setting:
            raise ValueError("Wrong boundary trial order")
        if any(set(row[k]) != set(ENGINES) for k in ("peaks", "median_mib_s", "mib_s")):
            raise ValueError("Incomplete engine set")
        for engine in ENGINES:
            peak = row["peaks"][engine]
            # CRLF, two hyphens and all but the boundary's last byte.
            limit = row["boundary"] + 3 if row["near"] else 0
            if not 0 <= peak <= limit:
                raise ValueError("Unexpected retained payload")
            validate_rate(row, engine)


def validate_rate(row, engine):
    rates = row["mib_s"][engine]
    if (len(rates) != 8 or any(not isfinite(r) or r <= 0 for r in rates)
            or median(rates) != row["median_mib_s"][engine]):
        raise ValueError("Invalid rates or median")


def validate_prefix(rows):
    settings = product((3, 64), ("plain", "early", "late"), (1, 4, 32))
    for row, (length, kind, read) in zip(rows, settings, strict=True):
        if (row["boundary"], row["kind"], row["read"]) != (length, kind, read):
            raise ValueError("Wrong prefix trial order")
        for engine in ENGINES:
            validate_rate(row, engine)
            limit = 0 if kind == "plain" else length + 3
            if kind == "early" and engine != "baseline":
                limit = 1
            # Each 128-byte block begins at a read boundary. A retained
            # prefix of m reads causes joins of 2, 3, ..., m+1 reads.
            m = limit // read
            expected = dict(peak=m * read)
            if engine != "python":
                expected.update(joins=16 * m, joined_bytes=16 * read * m * (m + 3) // 2)
            if row["retention"][engine] != expected:
                raise ValueError(f"Changed retention for {engine}: {length}, {kind}, {read}")


if __name__ == "__main__":
    rows = list(map(json.loads, sys.stdin))
    if sys.argv[1:] == ["--prefix"]:
        validate_prefix(rows)
        print("Verified prefix retention and rates for", len(rows), "settings")
        sys.exit(0)
    validate(rows)
    for name in ENGINES:
        wins = sum(r["median_mib_s"][name] == max(r["median_mib_s"].values()) for r in rows)
        print(name, "fastest settings", wins, "max undelivered bytes",
              max(r["peaks"][name] for r in rows))
