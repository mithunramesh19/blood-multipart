"""Experimental top-three BM25 over a snapshot of an existing porter unicode61 table."""
from array import array
from contextlib import closing
import ctypes as c
from functools import cache
from math import log
from pathlib import Path
import re
import sqlite3


@cache
def _kernel():
    fn = c.CDLL(str(Path(__file__).with_name("release.so"))).bm25
    fn.argtypes = [c.c_void_p, c.c_size_t] * 7
    fn.restype = c.c_uint64
    return fn


def _tokens(question):
    # An isolated FTS table gives each quoted query word the corpus's
    # tokenizer. A quoted phrase spanning multiple tokens needs positions.
    words = re.findall(r"\w+", question)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE q USING fts5(body, tokenize='porter unicode61')")
        db.execute("CREATE VIRTUAL TABLE terms USING fts5vocab(q, 'instance')")
        db.executemany("INSERT INTO q VALUES (?)", ((w,) for w in words))
        result = []
        for term, offset in db.execute("SELECT term, offset FROM terms ORDER BY doc, offset"):
            if offset:
                raise ValueError("Multi-token phrase requires the SQLite ranker")
            result.append(term)
        return result


class Ranker:
    """Snapshot one immutable docs table. Later writes require a new snapshot."""

    def __init__(self, db):
        self.rows = []
        indices = {}
        for rowid, *row in db.execute("SELECT rowid,path,start,body FROM docs ORDER BY rowid"):
            indices[rowid] = len(self.rows)
            self.rows.append(tuple(row))
        lengths = [0] * len(self.rows)
        self.vocab = {}
        self.pairs = array("Q")
        self.offsets = array("Q")
        db.execute("CREATE VIRTUAL TABLE temp.bm25_terms USING fts5vocab(main, docs, 'instance')")
        try:
            for term, doc, freq in db.execute(
                    "SELECT term,doc,count(*) FROM bm25_terms GROUP BY term,doc ORDER BY term,doc"):
                if term not in self.vocab:
                    self.vocab[term] = len(self.vocab)
                    self.offsets.append(len(self.pairs))
                i = indices[doc]
                lengths[i] += freq
                self.pairs.extend((i, freq))
        finally:
            db.execute("DROP TABLE temp.bm25_terms")
        self.offsets.append(len(self.pairs))
        self.idf = array("d")
        for a, b in zip(self.offsets, self.offsets[1:]):
            docs = (b-a)//2
            weight = log((len(lengths) - docs + .5) / (docs + .5))
            self.idf.append(weight if weight > 0 else 1e-6)
        avg = sum(lengths) / len(lengths) if lengths and self.vocab else 1
        self.norm = array("d", (1.2 * (.25 + .75 * n / avg) for n in lengths))

    def _python(self, query):
        scores = [0.0] * len(self.rows)
        for term in query:
            for i in range(self.offsets[term], self.offsets[term+1], 2):
                doc, freq = self.pairs[i], self.pairs[i+1]
                scores[doc] += self.idf[term] * ((freq * 2.2) / (freq + self.norm[doc]))
        matches = [i for i, score in enumerate(scores) if score > 0]
        return sorted(matches, key=scores.__getitem__, reverse=True)[:3]

    def _blood(self, query):
        scores = array("d", [0]) * len(self.rows)
        best = array("Q", [0]) * 3
        buffers = (query, self.offsets, self.pairs, self.idf, self.norm, scores, best)
        status = _kernel()(*(x for buf in buffers for x in buf.buffer_info()))
        if not 1 <= status <= 4:
            raise ValueError("Invalid BM25 input")
        return best[:status-1]

    def retrieve(self, question, engine="blood"):
        if engine not in ("blood", "python"):
            raise ValueError("Unknown ranker")
        query = array("Q", (self.vocab[t] for t in _tokens(question) if t in self.vocab))
        if not query:
            return []
        ids = self._blood(query) if engine == "blood" else self._python(query)
        return [self.rows[i] for i in ids]
