"""Check that every server reports the same files before trusting its speed.

    python -m unittest bench/fastapi/test_bench.py
"""
import http.client
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import run  # noqa: E402

SMALL = {
    "one file": [("a.bin", run.binary(200_000))],
    "csv": [("a.csv", run.csv(200_000))],
    "folder": run.folder(50),
    "empty files": [("a", b""), ("b", b"x"), ("c", b"")],
}


class Servers(unittest.TestCase):
    def check(self, parser, routes):
        with run.server(parser) as port:
            for route in routes:
                for name, files in SMALL.items():
                    for pace in ({}, {"piece": 1000, "rate": 1e9}):
                        with self.subTest(route=route, body=name, **pace):
                            body, expected = run.multipart(files)
                            link = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
                            self.assertEqual(run.send(link, route, body, **pace)[1], expected)
                            link.close()

    def test_python(self):
        self.check("python", ["/stream/hash", "/form/hash"])

    def test_blood(self):
        self.check("blood", ["/stream/hash", "/form/hash"])

    def test_blood_parts(self):
        self.check("blood-parts", ["/stream/hash"])

    def test_streaming_rejects_a_cut_upload(self):
        body, _ = run.multipart(SMALL["folder"])
        for parser in ("python", "blood", "blood-parts"):
            with self.subTest(parser=parser), run.server(parser) as port:
                link = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
                with self.assertRaisesRegex(RuntimeError, "HTTP 400"):
                    run.send(link, "/stream/hash", body[:len(body) // 2])
                link.close()


if __name__ == "__main__":
    unittest.main()
