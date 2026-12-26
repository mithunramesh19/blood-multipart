from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import unittest

from search.report import summarize


class ReportTests(unittest.TestCase):
    def test_saved_visits_and_invalid_samples(self):
        for order in ("forward", "reverse", "stages"):
            path = Path(__file__).with_name(order + ".jsonl")
            rows = list(map(json.loads, path.read_text().splitlines()))
            with redirect_stdout(StringIO()):
                summarize(rows)
            for invalid in (rows[:-1], [rows[5], *rows[1:]],
                            [dict(rows[0], private_ms=0), *rows[1:]]):
                with self.assertRaises(ValueError):
                    summarize(invalid)
