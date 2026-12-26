import json
from pathlib import Path
import unittest

from search.cross_report import groups


class CrossTests(unittest.TestCase):
    def test_saved_results_and_corrupted_visits(self):
        rows = list(map(json.loads, Path(__file__).with_name("crossed.jsonl").read_text().splitlines()))
        self.assertEqual([len(g) for g in groups(rows)], [24, 24])
        for invalid in (rows[:-1], [rows[1], rows[0], *rows[2:]],
                        [dict(rows[0], scanner="blood"), *rows[1:]],
                        [dict(rows[0], offset=0), *rows[1:]],
                        [*rows[:96], *rows[96:][::-1]]):
            with self.assertRaises(ValueError):
                list(groups(invalid))
