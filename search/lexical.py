"""SQLite BM25 control using the same questions, corpus and offsets."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

from search.chunks import passages
from search.quality import CASES, FILES
from search.embeddings import embed, load_model


def build(words):
    db = sqlite3.connect(":memory:")
    db.execute("""CREATE VIRTUAL TABLE docs USING fts5(
        path UNINDEXED, start UNINDEXED, body, tokenize='porter unicode61')""")
    for path in FILES:
        text = Path(path).read_text(encoding="utf8")
        db.executemany("INSERT INTO docs VALUES (?, ?, ?)",
                       ((path, a, text[a:b]) for a, b in passages(text, words)))
    return db


def retrieve(db, question, limit=1, *, with_scores=False):
    terms = re.findall(r"\w+", question)
    if not terms:
        return []
    query = " OR ".join(f'"{term}"' for term in terms)
    columns = "path, start, body, rank" if with_scores else "path, start, body"
    return db.execute(f"""SELECT {columns} FROM docs WHERE docs MATCH ?
                         ORDER BY rank, rowid LIMIT ?""", (query, limit)).fetchall()


def fuse(*rankings):
    """Reciprocal rank fusion with equal weights and a fixed constant."""
    scores = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, 1):
            scores[hit] = scores.get(hit, 0) + 1 / (60 + rank)
    return sorted(scores, key=scores.get, reverse=True)


def main():
    model = load_model()
    for words in (64, 128, 256):
        with closing(build(words)) as db:
            corpus = db.execute("SELECT path, start, body FROM docs ORDER BY rowid").fetchall()
            vectors = embed(model, [text for _, _, text in corpus])
            for question, source, evidence in CASES:
                if not any(path == source and evidence in text for path, _, text in corpus):
                    raise ValueError(f"Evidence absent from passages for {question}")
                query, = embed(model, [question])
                order = (-(vectors @ query)).argsort(kind="stable")
                dense = [corpus[i] for i in order]
                lexical = retrieve(db, question, limit=len(corpus))
                rankings = {"vector": dense, "bm25": lexical, "fusion": fuse(dense, lexical)}
                for method, hits in rankings.items():
                    top = hits[:3]
                    rank = next((i for i, (path, _, text) in enumerate(top, 1)
                                 if path == source and evidence in text), None)
                    print(json.dumps(dict(words=words, method=method, question=question,
                                          evidence_rank=rank,
                                          hits=[(path, start) for path, start, _ in top])))


if __name__ == "__main__":
    main()
