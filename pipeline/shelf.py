"""Private HTTP reader. One admitted body and one active index per worker."""
import argparse
from http.server import ThreadingHTTPServer
from resource import RUSAGE_SELF, getrusage
from socket import gethostname
from threading import BoundedSemaphore
from time import perf_counter
from typing import ClassVar
from uuid import uuid4

from blood_ingest import SnapshotStore

from pipeline.worker import (
    MAX_BYTES,
    Handler,
    require_fields,
    validate,
    validate_docs,
    validate_question,
)
from search.reader import Reader, validate_citation


class UnknownSnapshot(Exception):
    pass


class ShelfHandler(Handler):
    body_limits: ClassVar[dict[str, int]] = {**Handler.body_limits, "/snapshots": MAX_BYTES, "/query": 16 * 1024}

    def process(self, size):
        if not self.server.gate.acquire(blocking=False):
            # A client may already be uploading. Closing immediately can reset
            # its connection before the 429 is received. Never parse this body.
            while size:
                chunk = self.rfile.read(min(size, 65536))
                if not chunk:
                    break
                size -= len(chunk)
            return 429, {"error": "Reader busy", "retryable": True}
        try:
            return super().process(size)
        except UnknownSnapshot:
            return 404, {"error": "Snapshot not found"}
        finally:
            self.server.gate.release()

    def run(self, payload):
        if self.path == "/snapshots":
            require_fields(payload, "docs", "splitter")
            docs, splitter = validate_docs(payload)
            start = perf_counter()
            key, built = self.server.store.ensure(docs, splitter=splitter)
            return self.metrics(start, perf_counter(), snapshot_id=key, built=built)

        if self.path == "/query":
            require_fields(payload, "snapshot_id", "question")
            question = validate_question(payload["question"])
            key = payload["snapshot_id"]
            return self.read(key, question, perf_counter(), snapshot_id=key)

        docs, question, splitter = validate(payload)
        start = perf_counter()
        key, built = self.server.store.ensure(docs, splitter=splitter)
        return self.read(key, question, start, docs, key=key, built=built)

    def read(self, snapshot, question, start, docs=None, **fields):
        try:
            index = self.server.store.open(snapshot)
        except FileNotFoundError as exc:
            raise UnknownSnapshot from exc
        with index:
            opened = perf_counter()
            hits = index.search(question)
        queried = perf_counter()
        prediction = self.server.reader.answer(question, hits)
        if prediction is None:
            return None
        doc, offset, text = prediction
        if docs is None:
            if not text or not any(d == doc and offset >= a and passage.startswith(text, offset - a)
                                   for d, a, passage in hits):
                raise ValueError("Citation outside retrieved passage")
        else:
            validate_citation(docs, hits, prediction)
        end = perf_counter()
        return self.metrics(start, opened, **fields, doc=doc, offset=offset, answer=text,
                            query_ms=(queried-opened)*1000, reader_ms=(end-queried)*1000)

    def metrics(self, start, opened, **fields):
        return dict(**fields, snapshot_ms=(opened-start)*1000,
                    peak_rss_kib=getrusage(RUSAGE_SELF).ru_maxrss,
                    worker=gethostname(), instance=self.server.instance)


class Shelf(ThreadingHTTPServer):
    def __init__(self, address, folder, reader):
        super().__init__(address, ShelfHandler)
        self.store = SnapshotStore(folder)
        self.reader = reader
        self.gate = BoundedSemaphore(1)
        self.instance = uuid4().hex


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8080, type=int)
    parser.add_argument("--folder", required=True)
    args = parser.parse_args()
    with Shelf((args.host, args.port), args.folder, Reader()) as server:
        server.serve_forever()
