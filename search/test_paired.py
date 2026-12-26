from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import unittest

from search.paired_report import paired


class PairTests(unittest.TestCase):
    def test_reject_missing_swapped_and_mismatched_bursts(self):
        rows = list(map(json.loads, Path(__file__).with_name("scanners.jsonl").read_text().splitlines()))
        with redirect_stdout(StringIO()):
            paired(rows)
            for invalid in (rows[:-1], [rows[1], rows[0], *rows[2:]],
                            [dict(rows[0], workers=4), *rows[1:]]):
                with self.assertRaises(ValueError):
                    paired(invalid)
