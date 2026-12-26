"""Keep one immutable BM25 snapshot. Rebuild on any text change."""
import argparse
from contextlib import closing
import json
from time import perf_counter_ns

from search.heldout import corpus, split
from search.lexical import retrieve
from search.ranking import Ranking


class Snapshot:
    def __init__(self, splitter, *, reuse=True):
        self.splitter = splitter
        self.reuse = reuse
        self.docs = self.index = None

    def update(self, docs):
        docs = tuple(docs)
        if any(not isinstance(text, str) for text in docs):
            raise TypeError("Expected decoded strings")
        if self.reuse and docs == self.docs:
            return False
        replacement = Ranking(docs, "both", splitter=self.splitter)
        self.close()
        self.index, self.docs = replacement, docs
        return True

    def query(self, question):
        return retrieve(self.index.db, question, 3)

    def close(self):
        if self.index is not None:
            self.index.close()
            self.index = self.docs = None


def measure(rounds=6):
    from search.blood_split import split as native

    docs, cases = corpus()
    questions = [c["question"] for c in cases if c["fold"] == "test"]
    first, second = docs
    one = ["revisionmarker " + first, second]
    both = ["replacement " + first, "replacement " + second]
    sequence = [docs, docs, one, one, both, both, docs, docs]
    references = {}
    for snapshot in (docs, one, both):
        with closing(Ranking(snapshot, "both")) as index:
            references[tuple(snapshot)] = index.rows, [retrieve(index.db, q, 3) for q in questions]
    for trial in range(rounds):
        arms = [(name, splitter, reuse) for name, splitter in
                (("python", split), ("blood", native)) for reuse in (False, True)]
        if trial % 2:
            arms.reverse()
        for name, splitter, reuse in arms:
            with closing(Snapshot(splitter, reuse=reuse)) as index:
                for step, snapshot in enumerate(sequence):
                    incoming = [text.encode().decode() for text in snapshot]
                    start = perf_counter_ns()
                    rebuilt = index.update(incoming)
                    first_hit = index.query(questions[0])
                    end = perf_counter_ns()
                    rows, hits = references[tuple(snapshot)]
                    if rebuilt != (not reuse or step % 2 == 0):
                        raise ValueError("Wrong snapshot decision")
                    if first_hit != hits[0] or index.index.rows != rows:
                        raise ValueError("Snapshot diverged from clean Python rebuild")
                    if trial == 0 and [index.query(q) for q in questions] != hits:
                        raise ValueError("Top three passages differ from clean Python rebuild")
                    yield dict(trial=trial, splitter=name, reuse=reuse, step=step,
                               rebuilt=rebuilt, hit_ms=(end-start)/1e6)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    for row in measure(1 if parser.parse_args().smoke else 6):
        print(json.dumps(row))
