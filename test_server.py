"""HTTP integration tests using the compiled parser and pinned reference."""

import hashlib
import http.client
import json
import threading
import unittest
from unittest.mock import patch

import server

BOUNDARY = b"----WebKitFormBoundaryAu48Z"
HEAD = (b"--" + BOUNDARY + b'\r\nContent-Disposition: form-data; name="file"; '
        b'filename="example.bin"\r\nContent-Type: application/octet-stream\r\n\r\n')
END = b"\r\n--" + BOUNDARY + b"--"


class Demo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        worker = threading.Thread(target=cls.http.serve_forever, daemon=True)
        worker.start()
        cls.addClassCleanup(cls.http.server_close)
        cls.addClassCleanup(cls.http.shutdown)

    def request(self, body=None, **headers):
        connection = http.client.HTTPConnection(*self.http.server_address, timeout=20)
        self.addCleanup(connection.close)
        if body is None:
            connection.request("GET", "/")
        else:
            headers.setdefault("Content-Type", f'multipart/form-data; boundary="{BOUNDARY.decode()}"')
            connection.request("POST", "/upload", body, headers)
        response = connection.getresponse()
        data = response.read()
        return response.status, data if body is None else json.loads(data)

    def test_page(self):
        status, html = self.request()
        self.assertEqual(status, 200)
        self.assertIn(b"/upload", html)

    def test_binary_and_empty_file(self):
        for file, ending in [(bytes(range(256)) * 300 + b"\r\n", END), (b"", END + b"\r\n")]:
            status, data = self.request(HEAD + file + ending)
            self.assertEqual(status, 200, data)
            self.assertEqual(data["bytes"], len(file))
            self.assertEqual(data["sha256"], hashlib.sha256(file).hexdigest())
            for parser in ("blood", "python"):
                self.assertGreater(data[parser]["ms"], 0)
                self.assertGreater(data[parser]["rssKiB"], 0)

    @patch("server.bench.measure")
    def test_invalid_uploads_never_timed(self, measure):
        with server.Handler.measuring:
            self.assertEqual(self.request(HEAD + END)[0], 409)
        self.assertEqual(self.request(HEAD + END, **{"Content-Type": "text/plain"})[0], 400)
        self.assertEqual(self.request(HEAD + b"truncated")[0], 400)
        self.assertEqual(self.request(HEAD.replace(b"filename", b"other") + END)[0], 400)
        self.assertEqual(self.request(HEAD + b"a\r\n" + HEAD + b"b" + END)[0], 422)
        self.assertEqual(self.request(b"", **{"Content-Length": str(server.MAX_BODY + 1)})[0], 413)
        with patch.object(server, "MAX_FILE", 1):
            self.assertEqual(self.request(HEAD + b"ab" + END)[0], 413)
        measure.assert_not_called()

    def test_completed_request_does_not_block_next_upload(self):
        sent, finish = threading.Event(), threading.Event()
        reply = server.Handler.reply

        def pause_after_send(handler, status, *args):
            reply(handler, status, *args)
            if status == 400:
                sent.set()
                finish.wait(timeout=5)

        with patch.object(server.Handler, "reply", pause_after_send):
            try:
                self.assertEqual(self.request(b"", **{"Content-Type": "text/plain"})[0], 400)
                self.assertTrue(sent.wait(timeout=2))
                oversized = {"Content-Length": str(server.MAX_BODY + 1)}
                self.assertEqual(self.request(b"", **oversized)[0], 413)
            finally:
                finish.set()
