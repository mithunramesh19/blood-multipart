"""Exercise both snapshot routes over HTTP with the local extractive model."""
import json
import unittest
from http.client import HTTPConnection
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from pipeline.shelf import Shelf
from pipeline.test_shelf import REQUEST
from search.reader import Reader

UPLOAD = {"docs": REQUEST["docs"], "splitter": REQUEST["splitter"]}
QUESTION = REQUEST["question"]


class SnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        reader = Reader()

        def start():
            server = Shelf(("127.0.0.1", 0), directory.name, reader)
            cls.addClassCleanup(server.server_close)
            Thread(target=server.serve_forever, daemon=True).start()
            cls.addClassCleanup(server.shutdown)
            return server

        cls.first, cls.second = start(), start()

    def post(self, path, payload, status=200, *, other=False, headers=None):
        server = self.second if other else self.first
        conn = HTTPConnection(*server.server_address, timeout=10)
        self.addCleanup(conn.close)
        body = payload if isinstance(payload, bytes) else json.dumps(payload)
        conn.request("POST", path, body, {"Content-Type": "application/json", **(headers or {})})
        response = conn.getresponse()
        self.assertEqual(response.status, status)
        return json.load(response)

    def test_build_once_then_answer_on_a_different_worker(self):
        ids = set()
        for splitter in ("python", "blood"):
            upload = dict(UPLOAD, splitter=splitter, docs=[UPLOAD["docs"][0], "Rome in Italy."])
            created = self.post("/snapshots", upload)
            self.assertTrue(created["built"])
            key = created["snapshot_id"]
            ids.add(key)
            found = self.post("/snapshots", upload, other=True)
            self.assertFalse(found["built"])
            self.assertEqual(found["snapshot_id"], key)
            result = self.post("/query", {"snapshot_id": key, "question": QUESTION}, other=True)
            self.assertEqual(result["snapshot_id"], key)
            self.assertNotEqual(created["instance"], result["instance"])
            self.assertEqual((result["doc"], result["offset"], result["answer"]), (0, 27, "Paris"))
            for row in (created, found, result):
                self.assertTrue(row["worker"])
                self.assertGreater(row["peak_rss_kib"], 0)
                self.assertGreaterEqual(row["snapshot_ms"], 0)
            for field in ("query_ms", "reader_ms"):
                self.assertGreaterEqual(result[field], 0)
            old = self.post("/answer", dict(upload, question=QUESTION))
            self.assertFalse(old["built"])
            self.assertEqual(old["key"], key)
        self.assertEqual(len(ids), 2)

    def test_invalid_payloads_and_unknown_ids(self):
        for invalid in (None, REQUEST, dict(UPLOAD, docs=["missing"]),
                        dict(UPLOAD, docs=["  ", "a"]), dict(UPLOAD, docs=["a", "\ud800"]),
                        dict(UPLOAD, splitter="other"), b"\xff", b"{}[]",
                        b'{"docs":["a","b"],"splitter":"python","splitter":"blood"}'):
            self.post("/snapshots", invalid, 400)
        query = {"snapshot_id": "0" * 64, "question": QUESTION}
        self.post("/query", query, 404)
        for bad_id in ("", "../secret", "a"*65, "A"*64, "a"*64+"\n", None, [], 1):
            self.post("/query", dict(query, snapshot_id=bad_id), 400)
        for question in (False, [], None, "", " ", "\ud800", "x"*1025):
            self.post("/query", dict(query, question=question), 400)
        self.post("/query", dict(query, docs=UPLOAD["docs"]), 400)
        self.post("/query", query, 415, headers={"Content-Type": "text/plain"})
        self.post("/query", query, 415, headers={"Content-Encoding": "gzip"})
        self.post("/query", query, 400, headers={"Content-Length": "1_0"})
        self.post("/query", query, 400, headers={"Transfer-Encoding": "chunked"})
        self.post("/query", query, 413, headers={"Content-Length": str(16*1024 + 1)})
        self.post("/snapshots", UPLOAD, 413, headers={"Content-Length": str(8*1024**2 + 1)})

    def test_busy_before_decoding_and_citation_check(self):
        with self.first.gate:
            for path in ("/snapshots", "/query"):
                self.assertTrue(self.post(path, b"bad json", 429)["retryable"])
        key = self.post("/snapshots", UPLOAD)["snapshot_id"]
        query = {"snapshot_id": key, "question": QUESTION}
        self.post("/query", dict(query, question="notpresent"), 422)
        self.post("/query", dict(query, question="a " * 450), 400)
        self.post("/query", dict(query, question="?" * 513), 400)
        for wrong in ((False, 27, "Paris"), (0, False, "The"), (0, 28, "Paris"), (1, 27, "Paris"), (0, 27, ""), (0, 27, "Paris...")):
            with patch.object(self.first.reader, "answer", return_value=wrong):
                self.post("/query", query, 500)
        body = json.dumps(query).encode().ljust(16 * 1024)
        self.assertEqual(self.post("/query", body)["answer"], "Paris")

    def test_rejected_question_does_not_publish(self):
        docs = ["This request must never be indexed.", "A second entry."]
        for question in ("x " * 445, "?" * 513):
            self.post("/answer", dict(UPLOAD, docs=docs, question=question), 400)
        result = self.post("/snapshots", dict(UPLOAD, docs=docs))
        self.assertTrue(result["built"])

    def test_reader_errors_are_opaque_and_release_the_gate(self):
        key = self.post("/snapshots", UPLOAD)["snapshot_id"]
        query = dict(snapshot_id=key, question=QUESTION)
        for error in (RuntimeError, ValueError, FileNotFoundError):
            with self.subTest(error=error), patch.object(self.first.reader, "answer",
                                                          side_effect=error("private text")):
                body = self.post("/query", query, 500)
                self.assertNotIn("private text", str(body))
            self.assertEqual(self.post("/query", query)["answer"], "Paris")

    def test_damaged_snapshot_is_not_a_missing_id_or_client_error(self):
        upload = dict(UPLOAD, docs=["A separate collection", "only for this test"])
        key = self.post("/snapshots", upload)["snapshot_id"]
        path = self.first.store.folder / f"{key}.sqlite"
        path.write_bytes(b"invalid database")
        self.post("/query", dict(snapshot_id=key, question=QUESTION), 500)
        self.post("/snapshots", upload, 500)
        self.assertEqual(path.read_bytes(), b"invalid database")
