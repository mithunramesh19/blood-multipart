"""Build passage indexes without exposing answer labels to retrieval."""
from contextlib import closing
import json
import sqlite3
import sys

from search.embeddings import embed, load_model
from search.heldout import corpus, split, SPLITS
from search.lexical import fuse, retrieve


def open_fts():
    db = sqlite3.connect(":memory:")
    db.execute("""CREATE VIRTUAL TABLE docs USING fts5(
        path UNINDEXED, start UNINDEXED, body, tokenize='porter unicode61')""")
    return db


class Ranking:
    def __init__(self, docs, layout, model=None, *, splitter=split):
        overlap, headings = SPLITS[layout]
        self.rows = [(i, a, text[a:b]) for i, text in enumerate(docs)
                     for a, b in splitter(text, 128, overlap, headings)]
        self.model = model
        if model is not None:
            self.vectors = embed(model, [text for _, _, text in self.rows])
        self.db = open_fts()
        self.db.executemany("INSERT INTO docs VALUES (?, ?, ?)", self.rows)
        self.db.commit()

    def close(self):
        self.db.close()

    def results(self, question):
        sparse = retrieve(self.db, question, len(self.rows))
        if self.model is None:
            return {"bm25": sparse[:3]}
        query, = embed(self.model, [question])
        order = (-(self.vectors @ query)).argsort(kind="stable")
        dense = [self.rows[i] for i in order]
        return {"bm25": sparse[:3], "vector": dense[:3], "fusion": fuse(dense, sparse)[:3]}


def rank(case, hits):
    for i, (doc, start, text) in enumerate(hits, 1):
        if doc == case["doc"] and any(pos >= start and text.startswith(answer, pos - start)
                                      for pos, answer in case["gold"]):
            return i
    return None


def evaluate(fold):
    if fold not in ("dev", "test"):
        raise ValueError("Expected dev or test")
    docs, cases = corpus()
    cases = [c for c in cases if c["fold"] == fold]
    model = load_model()
    for layout in SPLITS:
        with closing(Ranking(docs, layout, model)) as index:
            scores = {c["id"]: {key: rank(c, hits) for key, hits in
                      index.results(c["question"]).items()} for c in cases}
            for method in ("bm25", "vector", "fusion"):
                ranks = [result[method] for result in scores.values()]
                yield dict(fold=fold, layout=layout, method=method, passages=len(index.rows),
                           top1=ranks.count(1), top3=sum(bool(r) for r in ranks),
                           ranks=dict(zip(scores, ranks)))


if __name__ == "__main__":
    for row in evaluate(sys.argv[1]):
        print(json.dumps(row))
