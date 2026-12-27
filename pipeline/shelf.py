"""Private HTTP reader. One admitted body and one active index per worker."""
import argparse
from http.server import ThreadingHTTPServer
from resource import RUSAGE_SELF, getrusage
from socket import gethostname
from threading import BoundedSemaphore
from time import perf_counter
from uuid import uuid4

from pipeline.cache import lookup
from pipeline.worker import Handler, validate
from search.reader import Reader, validate_citation


class ShelfHandler(Handler):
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
        finally:
            self.server.gate.release()

    def run(self, payload):
        docs, question, splitter = validate(payload)
        start = perf_counter()
        index, built, key = lookup(self.server.folder, docs, splitter)
        opened = perf_counter()
        with index:
            hits = index.search(question)
        queried = perf_counter()
        prediction = self.server.reader.answer(question, hits)
        if prediction is None:
            return None
        validate_citation(docs, hits, prediction)
        end = perf_counter()
        doc, offset, text = prediction
        return dict(doc=doc, offset=offset, answer=text, built=built, key=key,
                    snapshot_ms=(opened-start)*1000, query_ms=(queried-opened)*1000,
                    reader_ms=(end-queried)*1000, peak_rss_kib=getrusage(RUSAGE_SELF).ru_maxrss,
                    worker=gethostname(), instance=self.server.instance)


class Shelf(ThreadingHTTPServer):
    def __init__(self, address, folder, reader):
        super().__init__(address, ShelfHandler)
        self.folder = folder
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
