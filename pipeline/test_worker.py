import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer

from pipeline.worker import Handler, MAX_BYTES
from search.reader import Reader

REQUEST = dict(docs=["🧭 The capital of France is Paris.", "Other cities include London."],
               question="What is the capital of France?", splitter="python")


class WorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.addClassCleanup(cls.server.server_close)
        cls.server.reader = Reader()
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.shutdown)

    def post(self, payload, status, headers=None):
        client = HTTPConnection(*self.server.server_address, timeout=10)
        self.addCleanup(client.close)
        client.request("POST", "/answer", json.dumps(payload),
                       {"Content-Type": "application/json", **(headers or {})})
        response = client.getresponse()
        self.assertEqual(response.status, status)
        return json.load(response)

    def test_character_citation_for_both_splitters(self):
        for name in ("python", "blood"):
            answer = self.post(dict(REQUEST, splitter=name), 200)
            self.assertEqual((answer["doc"], answer["offset"], answer["answer"]), (0, 27, "Paris"))
            self.assertEqual(answer["passages"], 2)
            for key in ("split_ms", "index_ms", "query_ms", "reader_ms", "cpu_ms",
                        "peak_rss_kib", "minor_faults"):
                self.assertGreaterEqual(answer[key], 0)

    def test_reject_bad_request_and_missing_evidence(self):
        for payload in (None, {}, dict(REQUEST, docs=["one"]), dict(REQUEST, splitter="other"),
                        dict(REQUEST, docs=["abc", "\ud800"]), dict(REQUEST, question="x"*2048)):
            self.post(payload, 400)
        self.post(REQUEST, 413, {"Content-Length": str(MAX_BYTES+1)})
        self.post(dict(REQUEST, question="noSuchHit"), 422)
