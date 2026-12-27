"""Run from the clean wheel venv without the benchmark service or ONNX."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import threading
import unittest

from blood_ingest.client import SnapshotClient, ServiceError


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests.append((self.path, None))
        self.send_error(405)

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, payload))
        self.send_response(self.server.status)
        if self.path != "/receiver" and self.server.status in (302, 307, 308):
            self.send_header("Location", "/receiver")
        self.end_headers()
        self.wfile.write(json.dumps(self.server.result).encode())


class ClientTests(unittest.TestCase):
    def setUp(self):
        srv = self.srv = HTTPServer(("127.0.0.1", 0), Fixture)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        srv.requests, srv.status = [], 200
        srv.result = dict(snapshot_id="a"*64, doc=0, offset=0, answer="Paris")
        threading.Thread(target=srv.serve_forever, args=(.02,), daemon=True).start()
        self.client = SnapshotClient(f"http://127.0.0.1:{srv.server_port}")

    def test_documents_sent_once(self):
        docs = ["Paris is in France.", "Lima is in Peru."]
        key = self.client.publish(docs)
        result = self.client.query(key, "City?")
        self.assertEqual(result["answer"], "Paris")
        self.assertEqual(self.srv.requests, [
            ("/snapshots", {"docs": docs, "splitter": "blood"}),
            ("/query", {"snapshot_id": "a"*64, "question": "City?"})])

    def test_rejects_wrong_identity_and_does_not_follow_redirects(self):
        with self.assertRaises(ValueError):
            self.client.query("b"*64, "City?")
        for status in (302, 404, 429):
            self.srv.status = status
            with self.assertRaises(ServiceError) as error:
                self.client.query("a"*64, "City?")
            self.assertEqual(error.exception.status, status)
        self.assertEqual(len(self.srv.requests), 4)

    def test_upload_never_reaches_redirect_target(self):
        for status in (302, 307, 308):
            self.srv.status = status
            with self.assertRaises(ServiceError) as error:
                self.client.publish(["private", "documents"])
            self.assertEqual(error.exception.status, status)
        self.assertEqual([path for path, body in self.srv.requests], ["/snapshots"] * 3)

    def test_missing_citation(self):
        for result in (None, {"snapshot_id": "a"*64}, self.srv.result | {"offset": -1}):
            self.srv.result = result
            with self.assertRaises(ValueError):
                self.client.query("a"*64, "Where?")

    def test_reject_large_encoded_body_before_connecting(self):
        with self.assertRaisesRegex(ValueError, "byte"):
            self.client.publish(["字" * 3000000, "Rome"])
        with self.assertRaisesRegex(ValueError, "byte"):
            self.client.query("a" * 64, "?" * 16384)
        self.assertEqual(self.srv.requests, [])

    def test_bad_base(self):
        for url in ("file:///tmp/data", "http://user@internal", "https://", "http://host/query"):
            with self.assertRaises(ValueError):
                SnapshotClient(url)
