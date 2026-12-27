"""Measure a warm installed wheel in isolation. No checkout or downloads needed."""
from itertools import product
import json
from time import perf_counter_ns as clock

from blood_ingest import Index


def run(rounds=6):
    docs = [f"# City {n}\nSignal{n} runner 🚀. " + "railway station altitude " * 64
            for n in range(256)]
    names = ("python", "blood")
    arms = list(product(names, names))
    with Index(docs, splitter="python", postings="python") as reference:
        expected = reference.rows
        hits = reference.search("signal137")
        postings = reference.lookup("signal137")
        if not hits or hits[0][0] != 137 or not postings:
            raise ValueError("Missing known document")
    for i in range(-1, rounds):
        for splitter, engine in (arms if i % 2 == 0 else reversed(arms)):
            start = clock()
            with Index(docs, splitter=splitter, postings=engine) as index:
                built = clock()
                found = index.search("signal137")
                ids = index.lookup("signal137")
                end = clock()
                if found != hits or ids != postings or index.rows != expected:
                    raise ValueError("SDK index differs from Python baseline")
                if i >= 0:
                    yield dict(trial=i, splitter=splitter, postings=engine, passages=len(expected),
                               build_ms=(built-start)/1e6, ready_ms=(end-start)/1e6)


if __name__ == "__main__":
    for row in run():
        print(json.dumps(row))
