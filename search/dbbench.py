"""Compare local SQLite FTS5 with PostgreSQL GIN on identical decoded passages."""
import argparse
from contextlib import closing, contextmanager
from importlib.metadata import distribution
import json
from pathlib import Path
import re
import sqlite3
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from search.heldout import corpus
from search.lexical import retrieve
from search.ranking import open_fts, rank, Ranking


@contextmanager
def postgres():
    import psycopg

    # Keep both the cluster and its Unix socket in a private directory.
    binaries = distribution("pgserver").locate_file("pgserver/pginstall/bin")
    with TemporaryDirectory(dir="/tmp") as root:
        data = Path(root) / "data"
        ctl = [binaries / "pg_ctl", "-D", data, "-w", "-s"]
        subprocess.run([binaries / "initdb", "-D", data, "--no-locale", "-E", "UTF8",
                        "--auth-local=trust", "--auth-host=reject", "-U", "bench"],
                       check=True, stdout=subprocess.DEVNULL)
        subprocess.run([*ctl, "-l", Path(root) / "log", "-o", f'-h "" -k {root}', "start"],
                       check=True)
        try:
            with psycopg.connect(host=root, dbname="postgres", user="bench", port=5432,
                                 autocommit=True) as db:
                if db.execute("SHOW listen_addresses").fetchone() != ("",):
                    raise RuntimeError("Expected a socket-only server")
                yield db
        finally:
            subprocess.run([*ctl, "-m", "fast", "stop"], check=True)


def terms_query(question):
    return " | ".join(f"'{word}'" for word in re.findall(r"\w+", question))


def pg_search(db, question):
    terms = terms_query(question)
    if not terms:
        return []
    return db.execute("""SELECT path, pos, body FROM docs,
                         to_tsquery('english', %s) AS query
                         WHERE tokens @@ query
                         ORDER BY ts_rank_cd(tokens, query) DESC, path, pos LIMIT 3""",
                      (terms,)).fetchall()


def load_pg(db, rows, method):
    with db.transaction():
        db.execute("""CREATE TEMP TABLE docs (
            path int, pos int, body text,
            tokens tsvector GENERATED ALWAYS AS (to_tsvector('english', body)) STORED)""")
        with db.cursor() as cur:
            if method == "copy":
                with cur.copy("COPY docs (path,pos,body) FROM STDIN") as stream:
                    for row in rows:
                        stream.write_row(row)
            else:
                cur.executemany("INSERT INTO docs(path,pos,body) VALUES (%s,%s,%s)", rows)
        db.execute("CREATE INDEX ON docs USING gin(tokens)")
        db.execute("ANALYZE docs")


def verify_rows(rows, actual):
    if rows != actual:
        raise ValueError("Stored passages differ from the reference")


def run(pg, method, rows, cases):
    sqlite = method == "sqlite"
    start = perf_counter_ns()
    if sqlite:
        db = open_fts()
        db.executemany("INSERT INTO docs VALUES (?,?,?)", rows)
        db.commit()
    else:
        db = pg
        load_pg(db, rows, method)
    ready = perf_counter_ns()
    try:
        durations, hits = [], []
        for case in cases:
            before = perf_counter_ns()
            result = retrieve(db, case["question"], 3) if sqlite else pg_search(db, case["question"])
            durations.append((perf_counter_ns() - before) / 1e6)
            hits.append(result)
        sql = ("SELECT path,start,body FROM docs ORDER BY rowid" if sqlite else
               "SELECT path,pos,body FROM docs ORDER BY path,pos")
        verify_rows(rows, db.execute(sql).fetchall())
    finally:
        if sqlite:
            db.close()
        else:
            db.execute("DROP TABLE pg_temp.docs")
    ranks = [rank(case, result) for case, result in zip(cases, hits, strict=True)]
    return hits, dict(method=method, passages=len(rows), index_ms=(ready-start)/1e6,
                      query_ms=durations, median_query_ms=median(durations), ranks=ranks,
                      top1=ranks.count(1), top3=sum(bool(i) for i in ranks))


def measure(rounds):
    docs, cases = corpus()
    cases = [case for case in cases if case["fold"] == "test"]
    saved = Path(__file__).with_name("test.jsonl").read_text().splitlines()
    frozen = next(r for r in map(json.loads, saved) if (r["layout"], r["method"]) == ("both", "bm25"))
    if len(cases) != 96 or {case["id"] for case in cases} != frozen["ranks"].keys():
        raise ValueError("Wrong question cohort")
    with closing(Ranking(docs, "both")) as index:
        rows = index.rows
    expected = {}
    with postgres() as pg:
        for trial in range(rounds):
            methods = ("sqlite", "execute", "copy")
            for method in (methods if trial % 2 == 0 else methods[::-1]):
                hits, row = run(pg, method, rows, cases)
                if method == "sqlite" and row["ranks"] != [frozen["ranks"][c["id"]] for c in cases]:
                    raise ValueError("SQLite departed from the frozen BM25 scores")
                if expected.setdefault(method == "sqlite", hits) != hits:
                    raise ValueError("Retrieval changed across repetitions or load methods")
                yield dict(trial=trial, sqlite=sqlite3.sqlite_version,
                           postgres=pg.info.server_version, **row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    for sample in measure(1 if parser.parse_args().smoke else 6):
        print(json.dumps(sample), flush=True)
