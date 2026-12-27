"""Untimed Python allocation probes for a fresh SQLite index."""
import gc
import json
from itertools import product
import tracemalloc

from blood_ingest import Index
from blood_ingest.postings import encoder, index
from blood_ingest.search import fts
from pipeline.unseen import cohort


def probe(docs, encoding, inversion):
    result = {}
    def allocation(key):
        current, peak = tracemalloc.get_traced_memory()
        result[key + "_live"] = current
        result[key + "_peak"] = peak
        tracemalloc.reset_peak()

    def timed_encode(passages):
        allocation("split")
        values = encode(passages)
        allocation("encode")
        return values

    def timed_open():
        allocation("invert")
        return open_fts()

    module = encoder if encoding == "blood" else index
    encode, open_fts = module.encode, fts.open_fts
    module.encode, fts.open_fts = timed_encode, timed_open
    gc.collect()
    tracemalloc.start()
    try:
        with Index(docs, splitter="blood", encoder=encoding, postings=inversion):
            allocation("sql")
    finally:
        module.encode, fts.open_fts = encode, open_fts
        tracemalloc.stop()
    return dict(result, encoder=encoding, inversion=inversion)


if __name__ == "__main__":
    docs, _ = cohort()
    arms = list(product(("python", "blood"), repeat=2))
    for encoding, inversion in arms:
        with Index(["abc def"], splitter="blood", encoder=encoding, postings=inversion):
            pass
    for encoding, inversion in arms:
        print(json.dumps(probe(docs, encoding, inversion)), flush=True)
