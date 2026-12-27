"""Private single-request-at-a-time BM25 and extractive QA worker."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from resource import getrusage, RUSAGE_SELF
from time import perf_counter

from search.blood_split import split as blood
from search.heldout import split, SPLITS
from search.lexical import retrieve
from search.ranking import open_fts
from search.reader import Reader, validate_citation

SPLITTERS = {"python": split, "blood": blood}
MAX_BYTES = 8 * 1024**2


def answer(payload, reader):
    if not isinstance(payload, dict) or set(payload) != {"docs", "question", "splitter"}:
        raise ValueError("Expected docs, question, splitter")
    docs, question, name = payload["docs"], payload["question"], payload["splitter"]
    if (not isinstance(docs, list) or len(docs) != 2 or
            not all(isinstance(s, str) and s.strip() for s in [*docs, question]) or
            len(question) > 1024 or not isinstance(name, str) or name not in SPLITTERS):
        raise ValueError("Invalid request")
    for text in [*docs, question]:
        text.encode("utf-8")  # JSON can represent unpaired surrogate code points.

    before = getrusage(RUSAGE_SELF)
    start = perf_counter()
    rows = [(i, a, doc[a:b]) for i, doc in enumerate(docs)
            for a, b in SPLITTERS[name](doc, 128, *SPLITS["both"])]
    split_end = perf_counter()
    with closing(open_fts()) as db:
        db.executemany("INSERT INTO docs VALUES (?, ?, ?)", rows)
        db.commit()
        indexed = perf_counter()
        hits = retrieve(db, question, 3)
        queried = perf_counter()
        prediction = reader.answer(question, hits)
        if prediction is None:
            return None
        validate_citation(docs, hits, prediction)
        end = perf_counter()
    after = getrusage(RUSAGE_SELF)
    doc, offset, text = prediction
    return dict(doc=doc, offset=offset, answer=text, passages=len(rows),
                split_ms=(split_end-start)*1000, index_ms=(indexed-split_end)*1000,
                query_ms=(queried-indexed)*1000, reader_ms=(end-queried)*1000,
                cpu_ms=((after.ru_utime-before.ru_utime)+(after.ru_stime-before.ru_stime))*1000,
                peak_rss_kib=after.ru_maxrss, minor_faults=after.ru_minflt-before.ru_minflt)


class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/ready":
            return self.reply(200, {"ready": True})
        self.reply(404, {"error": "Unknown route"})

    def do_POST(self):
        if self.path != "/answer":
            return self.reply(404, {"error": "Unknown route"})
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "Expected JSON"})
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or "Transfer-Encoding" in self.headers:
            return self.reply(400, {"error": "Use one Content-Length"})
        try:
            size = int(lengths[0])
            if not 0 < size <= MAX_BYTES:
                return self.reply(413, {"error": "Body must be 1 to 8388608 bytes"})
            raw = self.rfile.read(size)
            if len(raw) != size:
                return self.reply(400, {"error": "Incomplete request"})
            result = answer(json.loads(raw.decode("utf8")), self.server.reader)
        except (ValueError, RecursionError):
            return self.reply(400, {"error": "Invalid request or unsupported question"})
        if result is None:
            return self.reply(422, {"error": "No matching passage"})
        self.reply(200, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8080, type=int)
    args = parser.parse_args()
    with HTTPServer((args.host, args.port), Handler) as server:
        server.reader = Reader()
        server.serve_forever()
