from http.client import HTTPConnection
import json
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest
from unittest.mock import patch

from pipeline.shelf import Shelf
from search.reader import Reader

REQUEST = dict(docs=["🧭 The capital of France is Paris.", "Other cities include London."],
               question="What is the capital of France?", splitter="blood")


class ShelfTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = Reader()

    def start(self, folder):
        server = Shelf(("127.0.0.1", 0), folder, self.reader)
        self.addCleanup(server.server_close)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        return server

    def client(self, server):
        client = HTTPConnection(*server.server_address, timeout=10)
        self.addCleanup(client.close)
        return client

    def post(self, server, data, status=200):
        conn = self.client(server)
        conn.request("POST", "/answer", json.dumps(data), {"Content-Type": "application/json"})
        reply = conn.getresponse()
        self.assertEqual(reply.status, status)
        return json.load(reply)

    def test_shared_folder(self):
        with TemporaryDirectory() as folder:
            first = self.start(folder)
            second = self.start(folder)
            self.post(first, None, 400)
            a = self.post(first, REQUEST)
            b = self.post(second, REQUEST)
            self.assertTrue(a["built"])
            self.assertFalse(b["built"])
            self.assertEqual(a["key"], b["key"])
            for response in (a, b):
                self.assertEqual((response["doc"], response["offset"], response["answer"]),
                                 (0, 27, "Paris"))
                for field in ("snapshot_ms", "query_ms", "reader_ms", "peak_rss_kib"):
                    self.assertGreaterEqual(response[field], 0)
            self.post(first, dict(REQUEST, question="notpresent"), 422)
            self.assertTrue(self.post(first, dict(REQUEST, splitter="python"))["built"])

    def test_busy_before_first_body_byte_and_retry(self):
        with TemporaryDirectory() as folder:
            server = self.start(folder)
            granted = Event()
            original = server.gate.acquire

            def observe(*args, **kwargs):
                acquired = original(*args, **kwargs)
                if acquired:
                    granted.set()
                return acquired

            first = self.client(server)
            body = json.dumps(REQUEST).encode()
            with patch.object(server.gate, "acquire", observe):
                first.putrequest("POST", "/answer")
                first.putheader("Content-Length", len(body))
                first.putheader("Content-Type", "application/json")
                first.endheaders()
                self.assertTrue(granted.wait(timeout=5))
            other = self.client(server)
            other.request("POST", "/answer", b" " * 4194304, {"Content-Type": "application/json"})
            reply = other.getresponse()
            self.assertEqual(reply.status, 429)
            self.assertEqual(reply.getheader("Retry-After"), "1")
            self.assertEqual(reply.getheader("Connection"), "close")
            reply.read()
            ready = self.client(server)
            ready.request("GET", "/ready")
            self.assertEqual(ready.getresponse().status, 200)
            first.send(body)
            self.assertEqual(json.load(first.getresponse())["answer"], "Paris")
            self.assertFalse(self.post(server, REQUEST)["built"])
