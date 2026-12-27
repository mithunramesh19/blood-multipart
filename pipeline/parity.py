"""Detect the same prediction regression across all deployment arms."""
import json
from pathlib import Path
import sys


def compare(local, cluster):
    for n, (baseline, row) in enumerate(zip(local, cluster, strict=True), start=1):
        for key in ("id", "parser", "splitter", "doc", "offset", "answer", "correct", "passages"):
            if baseline[key] != row[key]:
                raise ValueError(f"Cluster prediction differs at row {n}, field {key}")


if __name__ == "__main__":
    source = Path(__file__).with_name("gateway.jsonl")
    compare(map(json.loads, source.read_text().splitlines()), map(json.loads, sys.stdin))
