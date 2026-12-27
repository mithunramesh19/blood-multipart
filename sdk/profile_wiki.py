"""Run from the repository root with the installed Python wheel. No source SDK imports."""
from itertools import product
import json
from resource import RUSAGE_SELF, getrusage
import subprocess
import sys
from time import perf_counter_ns, process_time_ns

from blood_ingest import Index
from blood_ingest.postings import encoder, index
from blood_ingest.search import fts
from pipeline.unseen import cohort

ARMS = list(product(("python", "blood"), repeat=2))


def probe(split_docs, cases, encoding, inversion):
    result = {}
    start = 0

    def record(key):
        result[key + "_ms"] = (perf_counter_ns() - start)/1e6
        result[key + "_rss_kib"] = getrusage(RUSAGE_SELF).ru_maxrss

    def timed_encode(passages):
        record("split")
        values = encode(passages)
        record("encoded")
        return values

    def timed_open():
        record("inverted")
        return open_fts()

    # In a single-use subprocess, timestamp the boundaries inside the installed SDK.
    module = encoder if encoding == "blood" else index
    encode, open_fts = module.encode, fts.open_fts
    module.encode, fts.open_fts = timed_encode, timed_open
    cpu = process_time_ns()
    start = perf_counter_ns()
    record("initial")
    with Index(split_docs, splitter="blood", encoder=encoding, postings=inversion) as built:
        record("built")
        result["cpu_ms"] = (process_time_ns() - cpu)/1e6
        module.encode, fts.open_fts = encode, open_fts
        with Index(split_docs, splitter="python", encoder="python", postings="python") as reference:
            if reference.rows != built.rows:
                raise ValueError("Passages changed")
            terms, pairs = index.encode(row[2] for row in reference.rows)
            for term in terms:
                if reference.lookup(term) != built.lookup(term):
                    raise ValueError("Postings mismatch")
            for case in cases:
                if reference.search(case["question"]) != built.search(case["question"]):
                    raise ValueError("Rank mismatch")
        return dict(result, encoder=encoding, inversion=inversion, terms=len(terms),
                    pairs=len(pairs)//2, queries=len(cases))


def measure():
    for trial in range(8):
        cut = trial % len(ARMS)
        arms = ARMS[cut:] + ARMS[:cut]
        for order, arm in enumerate(arms if trial < 4 else arms[::-1]):
            child = subprocess.check_output([sys.executable, "-m", "sdk.profile_wiki", *arm])
            yield dict(json.loads(child), trial=trial, order=order)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        print(json.dumps(probe(*cohort(), *sys.argv[1:])))
    else:
        for row in measure():
            print(json.dumps(row), flush=True)
