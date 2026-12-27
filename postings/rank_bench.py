"""Charge FTS preparation to all three paths and snapshot construction to both alternatives."""
from argparse import ArgumentParser
from contextlib import closing
import json
from pathlib import Path
from time import perf_counter_ns as clock

from postings.bm25 import Ranker
from search.heldout import corpus, split, SPLITS
from search.lexical import retrieve
from search.ranking import open_fts, rank


def measure(rounds):
    docs, cases = corpus()
    cases = [c for c in cases if c["fold"] == "test"]
    baseline = next(row["ranks"] for row in map(json.loads, Path("search/test.jsonl").read_text().splitlines())
                    if row["method"] == "bm25" and row["layout"] == "both")
    if set(baseline) != {case["id"] for case in cases}:
        raise ValueError("Unexpected question cohort")
    rows = [(i, a, text[a:b]) for i, text in enumerate(docs)
            for a, b in split(text, 128, *SPLITS["both"])]
    engines = ["sqlite", "python", "blood"]
    for trial in range(rounds):
        start = clock()
        with closing(open_fts()) as db:
            db.executemany("INSERT INTO docs VALUES (?, ?, ?)", rows)
            db.commit()
            built = clock()
            ranking = Ranker(db)
            indexed = clock()
            samples = []
            for i, case in enumerate(cases + cases):
                q = case["question"]
                first = (trial + i) % 3
                results, times = {}, {}
                for name in engines[first:] + engines[:first]:
                    begin = clock()
                    hits = retrieve(db, q, 3) if name == "sqlite" else ranking.retrieve(q, name)
                    times[name] = (clock() - begin) / 1e6
                    results[name] = hits
                if not results["blood"] == results["python"] == results["sqlite"]:
                    raise ValueError(f"Top three changed for {case['id']}")
                position = rank(case, results["sqlite"])
                if position != baseline[case["id"]]:
                    raise ValueError("Evidence rank changed")
                samples.append(dict(cycle=i // len(cases), id=case["id"], rank=position, ms=times))
            yield dict(trial=trial, passages=len(rows), terms=len(ranking.vocab),
                       postings=len(ranking.pairs)//2, sqlite_ms=(built-start)/1e6,
                       snapshot_ms=(indexed-built)/1e6, rows=samples)


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    for result in measure(1 if parser.parse_args().smoke else 6):
        print(json.dumps(result), flush=True)
