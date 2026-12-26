import json
from pathlib import Path
import unittest

from batches.report import check


class SavedEvidence(unittest.TestCase):
    def test_valid_and_broken_runs(self):
        lines = list(map(json.loads, Path("results/batches.jsonl").read_text().splitlines()))
        self.assertEqual(len(check(lines)), 48)
        for broken in (lines[:-1], lines[:2] + lines[1:-2] + lines[-1:]):
            with self.assertRaises(ValueError):
                check(broken)
        for key, value in [("growth_mib", -1), ("rolled", 0), ("p95_ms", 0), ("requests", 9)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                check(lines[:1] + [dict(lines[1], **{key: value})] + lines[2:])
