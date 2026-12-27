"""Calibrate a document-frequency ceiling on dev workload only."""
import argparse
from contextlib import closing
import json
import re
from statistics import median
from time import perf_counter_ns as clock

from postings.candidates import ranked_subset
from postings.index import encode, native, python_index
from search.heldout import corpus
from search.lexical import retrieve
from search.ranking import Ranking, rank


def candidates(question, vocab, lookup, limit):
    ids = set()
    for token in re.findall(r"\w+", question.casefold()):
        if token in vocab:
            postings = lookup(vocab[token])
            if len(postings) <= limit:
                ids.update(postings)
    return ids


def selective(db, question, vocab, lookup, limit):
    ids = candidates(question, vocab, lookup, limit)
    if not ids:
        return retrieve(db, question, 3), None
    return ranked_subset(db, question, ids), len(ids)


def calibrate(dev, vocab, lookup, total):
    # Prefer broad coverage under a five-percent median scan target.
    sample = {}
    for pct in (1, 2, 5, 10, 20):
        limit = total * pct // 100
        sample[limit] = median(len(candidates(q, vocab, lookup, limit)) or total for q in dev)
    return sample, max((k for k, v in sample.items() if v <= total * .05), default=0)


def measure(rounds):
    docs, cases = corpus()
    with closing(Ranking(docs, "both")) as index:
        vocab, pairs = encode(row[2] for row in index.rows)
        py = python_index(pairs, len(vocab)).__getitem__
        blood = native("release")(pairs, len(vocab))
        dev = [c["question"] for c in cases if c["fold"] == "dev"]
        sample, limit = calibrate(dev, vocab, blood, len(index.rows))
        engines = ("fts", "python", "blood")
        for trial in range(rounds):
            rows = []
            for i, case in enumerate(c for c in cases if c["fold"] == "test"):
                q = case["question"]
                j = (trial + i) % 3
                times, hits, counts = {}, {}, {}
                for name in engines[j:] + engines[:j]:
                    start = clock()
                    if name == "fts":
                        hits[name] = retrieve(index.db, q, 3)
                    else:
                        hits[name], counts[name] = selective(
                            index.db, q, vocab, py if name == "python" else blood, limit)
                    times[name] = (clock() - start) / 1e6
                if counts["python"] != counts["blood"] or hits["python"] != hits["blood"]:
                    raise ValueError("Posting filters disagree")
                rows.append(dict(id=case["id"], ms=times, candidates=counts["blood"],
                                 rank=rank(case, hits["fts"]), filtered_rank=rank(case, hits["blood"]),
                                 changed=hits["fts"] != hits["blood"]))
            yield dict(trial=trial, passages=len(index.rows), dev_medians=sample,
                       cutoff=limit, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    for result in measure(1 if parser.parse_args().smoke else 6):
        print(json.dumps(result), flush=True)
