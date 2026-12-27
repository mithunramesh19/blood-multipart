"""Optional exact postings before SQLite BM25. Keep all rows in FTS5 for IDF."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
from time import perf_counter_ns as clock

from postings.index import encode, native, python_index
from search.heldout import corpus
from search.lexical import retrieve
from search.ranking import Ranking, rank


def filtered(db, question, vocabulary, lookup):
    candidates = set()
    for term in re.findall(r"\w+", question.casefold()):
        if term in vocabulary:
            candidates.update(lookup(vocabulary[term]))
    return ranked_subset(db, question, candidates), len(candidates)


def ranked_subset(db, question, candidates):
    terms = re.findall(r"\w+", question)
    if not candidates or not terms:
        return []
    query = " OR ".join(f'"{word}"' for word in terms)
    # Ranking creates a fresh table in passage order with one-based row IDs.
    db.create_function("allowed", 1, lambda rowid: rowid - 1 in candidates)
    try:
        hits = db.execute("""SELECT path, start, body FROM docs
                             WHERE docs MATCH ? AND allowed(rowid)
                             ORDER BY rank, rowid LIMIT 3""", (query,)).fetchall()
    finally:
        db.create_function("allowed", 1, None)
    return hits


def measure(rounds):
    docs, cases = corpus()
    cases = [c for c in cases if c["fold"] == "test"]
    baseline = next(row["ranks"] for row in map(json.loads, Path("search/test.jsonl").read_text().splitlines())
                    if row["method"] == "bm25" and row["layout"] == "both")
    blood = native("release")
    with closing(Ranking(docs, "both")) as index:
        for trial in range(rounds):
            start = clock()
            vocabulary, pairs = encode(row[2] for row in index.rows)
            encoded = (clock() - start) / 1e6
            names = ("python", "blood") if trial % 2 == 0 else ("blood", "python")
            lookups, costs = {}, {}
            for name in names:
                start = clock()
                lookup = (blood(pairs, len(vocabulary)) if name == "blood" else
                          python_index(pairs, len(vocabulary)).__getitem__)
                costs[name] = (clock() - start) / 1e6
                lookups[name] = lookup
                del lookup  # Release both previous indexes before the next timed build.
            engines = ("fts", "python", "blood")
            rows = []
            for i, case in enumerate(cases):
                question = case["question"]
                times, hits, counts = {}, {}, {}
                j = (i + trial) % 3
                for engine in engines[j:] + engines[:j]:
                    start = clock()
                    if engine == "fts":
                        hits[engine] = retrieve(index.db, question, 3)
                    else:
                        hits[engine], counts[engine] = filtered(index.db, question, vocabulary, lookups[engine])
                    times[engine] = (clock() - start) / 1e6
                if hits["python"] != hits["blood"] or counts["python"] != counts["blood"]:
                    raise ValueError("Candidate output mismatch")
                if rank(case, hits["fts"]) != baseline[case["id"]]:
                    raise ValueError("Reference ranking changed")
                rows.append(dict(id=case["id"], candidates=counts["blood"], ms=times,
                                 changed=hits["fts"] != hits["blood"], rank=baseline[case["id"]],
                                 filtered_rank=rank(case, hits["blood"])))
            yield dict(trial=trial, passages=len(index.rows), encode_ms=encoded, build_ms=costs, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    for result in measure(1 if parser.parse_args().smoke else 6):
        print(json.dumps(result), flush=True)
