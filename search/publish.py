"""Publish a single two-part document atomically to SQLite or PostgreSQL."""
import argparse
from contextlib import closing, contextmanager
from itertools import product
import json
from math import isfinite
from pathlib import Path
import sqlite3
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from python_multipart import MultipartParser as Python
from python_multipart.exceptions import MultipartParseError

from native import MultipartParser as Blood
from search.dbbench import postgres

PARSERS = {"python": Python, "blood": Blood}
ENGINES = ("sqlite", "postgres")
SIZES = (256, 2048)
READS = (4, 64)
HEADER = b'--text\r\nContent-Disposition: form-data; name="file"; filename="page.txt"\r\n\r\n'


@contextmanager
def connections(engine):
    if engine == "sqlite":
        with TemporaryDirectory() as root:
            path = Path(root) / "data.db"
            with closing(sqlite3.connect(path)) as writer, closing(sqlite3.connect(path)) as reader:
                writer.execute("PRAGMA journal_mode=WAL")
                writer.execute("CREATE VIRTUAL TABLE pages USING fts5(part UNINDEXED, body)")
                yield writer, reader
    elif engine == "postgres":
        import psycopg
        with postgres() as writer, psycopg.connect(writer.info.dsn, autocommit=True) as reader:
            writer.execute("""CREATE TABLE pages (part int PRIMARY KEY, body text,
                tokens tsvector GENERATED ALWAYS AS (to_tsvector('simple', body)) STORED)""")
            writer.execute("CREATE INDEX ON pages USING gin(tokens)")
            yield writer, reader
    else:
        raise ValueError("Unknown engine")


def search(db, term):
    query = ("SELECT part FROM pages WHERE pages MATCH ? ORDER BY part"
             if isinstance(db, sqlite3.Connection) else
             "SELECT part FROM pages WHERE tokens @@ plainto_tsquery('simple', %s) ORDER BY part")
    return [part for part, in db.execute(query, (term,))]


def replace(db, parser_type, chunks):
    """Replace the only document in this private fixture database."""
    sqlite = isinstance(db, sqlite3.Connection)
    insert = ("INSERT INTO pages(part,body) VALUES (?,?)" if sqlite else
              "INSERT INTO pages(part,body) VALUES (%s,%s)")
    part = bytearray()
    count = 0
    ended = False

    def complete():
        nonlocal count
        if count >= 2:
            raise MultipartParseError("Too many parts")
        db.execute(insert, (count, part.decode()))
        count += 1
        part.clear()

    def finish():
        nonlocal ended
        ended = True

    parser = parser_type(b"text", {
        "on_part_data": lambda data, a, b: part.extend(memoryview(data)[a:b]),
        "on_part_end": complete,
        "on_end": finish,
    })
    with closing(parser), (db if sqlite else db.transaction()):
        db.execute("DELETE FROM pages")
        for chunk in chunks:
            parser.write(chunk)
        parser.finalize()
        if not ended or count != 2:
            raise MultipartParseError("Incomplete document")


def batch(term, size):
    token = term.encode()
    prefix = HEADER + token + b" title\r\n" + HEADER
    line = b"Buffering matters when the consumer reads slowly. "
    text = (token + b" " + line * (size // len(line) + 1))[:size]
    return prefix, text + b"\r\n--text--\r\n"


def expect(db, current, absent, parts):
    if search(db, current) != parts or search(db, absent):
        raise ValueError("Unexpected search visibility")


def exercise(writer, reader, parser, kib, read):
    factory = PARSERS[parser]
    replace(writer, factory, batch("orbit", 128))
    first, rest = batch("comet", kib * 1024)

    def upload(cut=False, probe=False):
        yield first
        if probe:
            expect(writer, "comet", "orbit", [0])
            expect(reader, "orbit", "comet", [0, 1])
        body = rest[:kib * 1024] if cut else rest
        for pos in range(0, len(body), read * 1024):
            yield body[pos:pos + read * 1024]
        if probe and not cut:
            # on_end has fired. The transaction still owns both rows.
            expect(writer, "comet", "orbit", [0, 1])
            expect(reader, "orbit", "comet", [0, 1])

    def verify():
        expect(reader, "comet", "orbit", [0, 1])
        stored = reader.execute("SELECT body FROM pages ORDER BY part").fetchall()
        if stored != [("comet title",), (rest[:kib * 1024].decode(),)]:
            raise ValueError("Unexpected stored text")

    try:
        replace(writer, factory, upload(cut=True, probe=True))
    except MultipartParseError:
        expect(reader, "orbit", "comet", [0, 1])
    else:
        raise ValueError("Truncated upload committed")

    replace(writer, factory, upload(probe=True))
    verify()
    replace(writer, factory, batch("orbit", 128))
    start = perf_counter()
    replace(writer, factory, upload())
    if search(reader, "comet") != [0, 1]:
        raise ValueError("Committed document unavailable")
    ms = (perf_counter() - start) * 1000
    verify()
    replace(writer, factory, upload())
    verify()
    return ms


def run(rounds):
    for engine in ENGINES:
        with connections(engine) as (writer, reader):
            for trial in range(rounds):
                for kib, read in product(SIZES, READS):
                    for parser in (reversed(PARSERS) if trial % 2 else PARSERS):
                        ms = exercise(writer, reader, parser, kib, read)
                        print(json.dumps(dict(engine=engine, trial=trial, parser=parser,
                                              kib=kib, read_kib=read, ready_ms=ms)), flush=True)


def report(rows):
    if len(rows) not in (16, 64):
        raise ValueError("Expected smoke or full run")
    samples = {}
    for row in rows:
        key = row["engine"], row["kib"], row["read_kib"], row["parser"], row["trial"]
        ms = row["ready_ms"]
        if key in samples or not isfinite(ms) or ms <= 0:
            raise ValueError("Invalid sample")
        samples[key] = ms
    print("engine payload_kib read_kib median_python_ms median_blood_ms")
    for engine, kib, read in product(ENGINES, SIZES, READS):
        values = [median(samples[engine, kib, read, p, t] for t in range(len(rows) // 16))
                  for p in PARSERS]
        print(engine, kib, read, *(round(ms, 2) for ms in values))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    flags = cli.add_mutually_exclusive_group()
    flags.add_argument("--smoke", action="store_true")
    flags.add_argument("--report", action="store_true")
    args = cli.parse_args()
    if args.report:
        report(list(map(json.loads, sys.stdin)))
    else:
        run(1 if args.smoke else 4)
