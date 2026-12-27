"""SQLite BM25 control using the same questions, corpus and offsets."""
from contextlib import closing
import json
from pathlib import Path

from search.chunks import passages
from search.fts import open_fts, retrieve
from search.quality import CASES, FILES
from search.embeddings import embed, load_model


def build(words):
    db = open_fts()
    for path in FILES:
        text = Path(path).read_text(encoding="utf8")
        db.executemany("INSERT INTO docs VALUES (?, ?, ?)",
                       ((path, a, text[a:b]) for a, b in passages(text, words)))
    return db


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
