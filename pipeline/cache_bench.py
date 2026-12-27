"""Time cold publication versus reuse from another process."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from blood_ingest import Index
from pipeline.cache import lookup
from search.heldout import corpus


def probe(folder, splitter):
    docs, cases = corpus()
    questions = [case["question"] for case in cases if case["fold"] == "test"]
    start = perf_counter_ns()
    index, built, key = lookup(folder, docs, splitter)
    with index:
        opened = perf_counter_ns()
        first = index.search(questions[0])
        end = perf_counter_ns()
        with Index(docs, splitter="python") as reference:
            if index.rows != reference.rows or first != reference.search(questions[0]):
                raise ValueError("Snapshot or first search diverged")
            if any(index.search(q) != reference.search(q) for q in questions):
                raise ValueError("Snapshot changed ranked passages")
    return dict(splitter=splitter, built=built, key=key, queries=len(questions),
                size_bytes=(Path(folder) / (key + ".sqlite")).stat().st_size,
                lookup_ms=(opened-start)/1e6, first_ms=(end-start)/1e6)


def measure(rounds):
    for trial in range(rounds):
        order = ("python", "blood") if trial % 2 == 0 else ("blood", "python")
        with TemporaryDirectory() as folder:
            for splitter in order:
                command = [sys.executable, "-m", "pipeline.cache_bench", "--probe", folder, splitter]
                cold, warm = (json.loads(subprocess.check_output(command)) for _ in range(2))
                if not cold["built"] or warm["built"] or cold["key"] != warm["key"]:
                    raise ValueError("Expected one build and one reuse")
                for row in (cold, warm):
                    yield dict(trial=trial, **row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe", nargs=2, metavar=("DIR", "SPLITTER"))
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if args.probe:
        print(json.dumps(probe(*args.probe)))
    else:
        for result in measure(1 if args.smoke else 6):
            print(json.dumps(result), flush=True)
