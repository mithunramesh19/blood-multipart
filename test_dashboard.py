"""Drive the real dashboard HTTP routes without running load on every test."""
import json
import threading
import unittest

import server


class Dashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.http.server_close)
        cls.addClassCleanup(cls.http.shutdown)

    def start(self, settings):
        import http.client
        conn = http.client.HTTPConnection(*self.http.server_address, timeout=10)
        self.addCleanup(conn.close)
        conn.request("POST", "/load/run", json.dumps(settings), {"Content-Type": "application/json"})
        res = conn.getresponse()
        return res.status, json.loads(res.read())

    def test_invalid_load_cannot_start(self):
        for config in ([], {}, {"chunk": 4096, "profile": "one", "nodelay": "no"}, {"chunk": 4096, "profile": "unknown"},
                       {"chunk": -1, "profile": "fields"}):
            self.assertEqual(self.start(config)[0], 400)

    def test_exclusive_load(self):
        with server.Handler.measuring:
            self.assertEqual(self.start({"chunk": 65536, "profile": "binary"})[0], 409)
