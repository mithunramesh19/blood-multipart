import json
from pathlib import Path
import unittest

from formats.report import load


class EvidenceTests(unittest.TestCase):
    def test_validate_saved_batches(self):
        rows = list(map(json.loads, Path("results/formats-http.jsonl").read_text().splitlines()))
        self.assertEqual(len(load(rows)), 256)
        for bad in (rows[:-1], rows[:-2] + rows[-1:], rows[:1] + [rows[2], rows[1]] + rows[3:]):
            with self.assertRaises(ValueError):
                load(bad)
        for key, value in (("sha256", "changed"), ("rss_mib", 0), ("samples", 1), ("p95_ms", 0)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                load(rows[:1] + [dict(rows[1], **{key: value})] + rows[2:])
