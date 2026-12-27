"""Private single-request-at-a-time BM25 and extractive QA worker."""
import argparse
import json
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from resource import RUSAGE_SELF, getrusage
from time import perf_counter
from typing import ClassVar

from search.reader import Reader, validate_citation

MAX_BYTES = 8 * 1024**2


def require_fields(payload, *fields):
    if not isinstance(payload, dict) or set(payload) != set(fields):
        raise ValueError("Unexpected fields")


def validate_docs(payload):
    docs, name = payload["docs"], payload["splitter"]
    if (not isinstance(docs, list) or len(docs) != 2 or
            not all(isinstance(s, str) and s.strip() for s in docs) or
            name not in ("python", "blood")):
        raise ValueError("Invalid documents or splitter")
    for text in docs:
        text.encode("utf-8")  # JSON can represent unpaired surrogate code points.
    return docs, name


def validate_question(question):
    if not isinstance(question, str) or not question.strip() or len(question) > 1024:
        raise ValueError("Invalid question")
    question.encode("utf-8")
    return question


def validate(payload):
    require_fields(payload, "docs", "question", "splitter")
    docs, name = validate_docs(payload)
    return docs, validate_question(payload["question"]), name


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def answer(payload, reader):
    from search.blood_split import split as blood
    from search.fts import open_fts, retrieve
    from search.heldout import SPLITS, split

    docs, question, name = validate(payload)
    splitter = blood if name == "blood" else split
    before = getrusage(RUSAGE_SELF)
    start = perf_counter()
    rows = [(i, a, doc[a:b]) for i, doc in enumerate(docs)
            for a, b in splitter(doc, 128, *SPLITS["both"])]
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
    return {"doc": doc, "offset": offset, "answer": text, "passages": len(rows),
                "split_ms": (split_end-start)*1000, "index_ms": (indexed-split_end)*1000,
                "query_ms": (queried-indexed)*1000, "reader_ms": (end-queried)*1000,
                "cpu_ms": ((after.ru_utime-before.ru_utime)+(after.ru_stime-before.ru_stime))*1000,
                "peak_rss_kib": after.ru_maxrss, "minor_faults": after.ru_minflt-before.ru_minflt}


class Handler(BaseHTTPRequestHandler):
    timeout = 30
    body_limits: ClassVar[dict[str, int]] = {"/answer": MAX_BYTES}

    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        if status == 429:
            self.send_header("Retry-After", "1")
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/ready":
            return self.reply(200, {"ready": True})
        self.reply(404, {"error": "Unknown route"})

    def do_POST(self):
        limit = self.body_limits.get(self.path)
        if limit is None:
            return self.reply(404, {"error": "Unknown route"})
        if (len(self.headers.get_all("Content-Type", [])) != 1 or
                self.headers.get_content_type() != "application/json" or
                "Content-Encoding" in self.headers):
            return self.reply(415, {"error": "Expected JSON"})
        lengths = self.headers.get_all("Content-Length", [])
        if (len(lengths) != 1 or "Transfer-Encoding" in self.headers or
                not lengths[0].isascii() or not lengths[0].isdigit()):
            return self.reply(400, {"error": "Use one Content-Length"})
        try:
            size = int(lengths[0])
            if not 0 < size <= limit:
                return self.reply(413, {"error": f"Body must be 1 to {limit} bytes"})
            status, data = self.process(size)
        except (ValueError, RecursionError):
            return self.reply(400, {"error": "Invalid request or unsupported question"})
        self.reply(status, data)

    def process(self, size):
        raw = self.rfile.read(size)
        if len(raw) != size:
            return 400, {"error": "Incomplete request"}
        result = self.run(json.loads(raw.decode("utf8"), object_pairs_hook=unique_fields))
        if result is None:
            return 422, {"error": "No matching passage"}
        return 200, result

    def run(self, payload):
        return answer(payload, self.server.reader)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8080, type=int)
    args = parser.parse_args()
    with HTTPServer((args.host, args.port), Handler) as server:
        server.reader = Reader()
        server.serve_forever()
