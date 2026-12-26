"""Compare rebuilding and refreshing one warm in-memory BM25 collection."""
from contextlib import closing
from itertools import zip_longest
import json
import argparse
from time import perf_counter_ns

from search.heldout import corpus, split, SPLITS
from search.lexical import retrieve
from search.ranking import open_fts, Ranking


class Reusable:
    def __init__(self, splitter):
        self.db = open_fts()
        self.splitter = splitter
        self.docs = ()

    def close(self):
        self.db.close()

    def refresh(self, docs):
        """Replace changed volumes atomically. Identity is the volume position."""
        docs = tuple(docs)
        if any(not isinstance(text, str) for text in docs):
            raise TypeError("Expected decoded strings")
        changed = 0
        with self.db:
            for i, (old, new) in enumerate(zip_longest(self.docs, docs)):
                if new == old:
                    continue
                changed += 1
                if old is not None:
                    self.db.execute("DELETE FROM docs WHERE path = ?", (i,))
                if new is None:
                    continue
                # Keep rank ties in source order after replacements, like a rebuild.
                if len(new) > 2**32:
                    raise ValueError("Volume exceeds the 32-bit character offset range")
                rows = [((i << 32) + a + 1, i, a, new[a:b])
                        for a, b in self.splitter(new, 128, *SPLITS["both"])]
                self.db.executemany("INSERT INTO docs(rowid,path,start,body) VALUES (?,?,?,?)", rows)
        self.docs = docs
        return changed


def measure(rounds=6):
    from search.blood_split import split as native

    docs, cases = corpus()
    questions = [c["question"] for c in cases if c["fold"] == "test"]
    for count in range(len(docs) + 1):
        edited = [("revisionmarker " if i < count else "") + text for i, text in enumerate(docs)]
        with closing(Ranking(edited, "both")) as reference:
            expected = [retrieve(reference.db, q, 3) for q in questions]
            rows = reference.rows
        for trial in range(rounds):
            arms = [(name, splitter, reuse) for name, splitter in
                    (("python", split), ("blood", native)) for reuse in (False, True)]
            if trial % 2:
                arms.reverse()
            for name, splitter, reuse in arms:
                # New decoded objects prevent identity from bypassing text comparison.
                incoming = [text.encode().decode() for text in edited]
                if reuse:
                    index = Reusable(splitter)
                    index.refresh(docs)
                start = perf_counter_ns()
                if reuse:
                    changed = index.refresh(incoming)
                else:
                    index = Ranking(incoming, "both", splitter=splitter)
                with closing(index):
                    ready = perf_counter_ns()
                    first = retrieve(index.db, questions[0], 3)
                    end = perf_counter_ns()
                    actual = index.db.execute("SELECT path,start,body FROM docs ORDER BY rowid").fetchall()
                    if actual != rows or first != expected[0] or (reuse and changed != count):
                        raise ValueError("Passages, first retrieval or refresh count diverged")
                    if trial == 0 and [retrieve(index.db, q, 3) for q in questions] != expected:
                        raise ValueError("Top three passages diverged from a clean rebuild")
                yield dict(changed=count, trial=trial, splitter=name, reuse=reuse,
                           passages=len(rows), index_ms=(ready-start)/1e6, hit_ms=(end-start)/1e6)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    for row in measure(1 if parser.parse_args().smoke else 6):
        print(json.dumps(row))
