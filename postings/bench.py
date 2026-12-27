"""One fresh Linux process per engine and trial."""
import argparse
import json
from pathlib import Path
import re
from resource import getrusage, RUSAGE_SELF
import sqlite3
import subprocess
import sys
from time import perf_counter_ns, process_time_ns

from postings.index import encode, native, python_index
from search.heldout import corpus, split

ENGINES = ("python", "release", "size", "sqlite")


def probe(engine):
    docs, cases = corpus()
    texts = [doc[a:b] for doc in docs for a, b in split(doc, 128, 32, True)]
    start = perf_counter_ns()
    vocabulary, pairs = encode(texts)
    encode_ms = (perf_counter_ns() - start) / 1e6
    queries = [[vocabulary[t] for t in re.findall(r"\w+", case["question"].casefold())
                if t in vocabulary] for case in cases if case["fold"] == "test"]
    terms = len(vocabulary)
    if engine in ("release", "size"):
        build = native(engine)
    cpu = process_time_ns()
    start = perf_counter_ns()
    if engine == "python":
        lookup = python_index(pairs, terms).__getitem__
    elif engine == "sqlite":
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE postings(term INTEGER, passage INTEGER,"
                   " PRIMARY KEY(term, passage)) WITHOUT ROWID")
        stream = iter(pairs)
        db.executemany("INSERT INTO postings VALUES (?, ?)", zip(stream, stream, strict=True))
        db.commit()

        def lookup(term):
            return [r[0] for r in db.execute(
                "SELECT passage FROM postings WHERE term=? ORDER BY passage", (term,))]
    else:
        lookup = build(pairs, terms)
    end = perf_counter_ns()
    cpu_ms = (process_time_ns() - cpu) / 1e6
    rss = getrusage(RUSAGE_SELF).ru_maxrss
    start_query = perf_counter_ns()
    hits = [set().union(*(lookup(term) for term in query)) for query in queries]
    query_ms = (perf_counter_ns() - start_query) / 1e6
    # Independent text oracle also catches bad ID encoding or deduplication.
    expected = [[] for _ in vocabulary]
    for passage, text in enumerate(texts):
        for word in set(re.findall(r"\w+", text.casefold())):
            expected[vocabulary[word]].append(passage)
    if any(list(lookup(term)) != row for term, row in enumerate(expected)):
        raise ValueError("Posting list mismatch")
    if any(actual != set().union(*(expected[term] for term in query))
           for query, actual in zip(queries, hits, strict=True)):
        raise ValueError("Candidate set mismatch")
    if engine == "sqlite":
        db.close()
    row = dict(engine=engine, terms=terms, passages=len(texts), pairs=len(pairs)//2,
               queries=len(hits), encode_ms=encode_ms, build_ms=(end-start)/1e6,
               build_cpu_ms=cpu_ms, peak_rss_kib=rss, union_ms=query_ms)
    if engine in ("release", "size"):
        row["library_bytes"] = Path(__file__).with_name(engine + ".so").stat().st_size
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe", choices=ENGINES)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if args.probe:
        print(json.dumps(probe(args.probe)))
    else:
        for trial in range(1 if args.smoke else 8):
            start = trial % len(ENGINES)
            for engine in ENGINES[start:] + ENGINES[:start]:
                command = [sys.executable, "-m", "postings.bench", "--probe", engine]
                row = json.loads(subprocess.check_output(command))
                print(json.dumps(dict(trial=trial, **row)), flush=True)
