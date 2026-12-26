import unittest

from native import MultipartParser
from native.boundary.prefix import measure, sample


class PrefixTests(unittest.TestCase):
    def test_early_mismatch_and_partial_match(self):
        for kind in ("early", "late"):
            result = measure(MultipartParser, sample(64, kind, 1))
            self.assertEqual(result["peak"], 67)
            self.assertEqual(result["joins"], 16 * 67)
            self.assertEqual(result["joined_bytes"], 16 * sum(range(2, 69)))

    def test_no_prefix_no_joins(self):
        result = measure(MultipartParser, sample(64, "plain", 1))
        self.assertEqual(result, dict(peak=0, joins=0, joined_bytes=0))

    def test_saved_join_totals_and_missing_runs(self):
        import json
        from pathlib import Path
        from native.boundary.report import validate_prefix

        rows = list(map(json.loads, Path("native/boundary/prefix.jsonl").read_text().splitlines()))
        validate_prefix(rows)
        with self.assertRaises(ValueError):
            validate_prefix(rows[:-1])
        rows[0]["retention"]["baseline"]["joined_bytes"] += 1
        with self.assertRaises(ValueError):
            validate_prefix(rows)
