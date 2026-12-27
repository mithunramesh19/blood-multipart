"""SQLite FTS5 shared by the offline SDK and the benchmark."""
import re
import sqlite3


def open_fts():
    db = sqlite3.connect(":memory:")
    db.execute("""CREATE VIRTUAL TABLE docs USING fts5(
        path UNINDEXED, start UNINDEXED, body, tokenize='porter unicode61')""")
    return db


def retrieve(db, question, limit=1, *, with_scores=False):
    terms = re.findall(r"\w+", question)
    if not terms:
        return []
    query = " OR ".join(f'"{term}"' for term in terms)
    columns = "path, start, body, rank" if with_scores else "path, start, body"
    return db.execute(f"""SELECT {columns} FROM docs WHERE docs MATCH ?
                         ORDER BY rank, rowid LIMIT ?""", (query, limit)).fetchall()
