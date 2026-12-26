import json
from pathlib import Path
import unittest

from native.streams import burst, report


class StreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_slow_sink_and_unpublished_partials(self):
        for parser in ("python", "blood"):
            group = await burst(parser, 1, 0, 256)
            self.assertEqual([r["published"] for r in group], [True] * 6 + [False] * 2)
            self.assertEqual([r["staged"] for r in group[-2:]], [1, 1])

    def test_report_checks_saved_streams(self):
        path = Path(__file__).with_name("streams.jsonl")
        rows = list(map(json.loads, path.read_text().splitlines()))
        report(rows)
        with self.assertRaises(ValueError):
            report(rows[:-1])
        with self.assertRaises(ValueError):
            report(rows[:-1] + [rows[0]])
        rows[-1]["published"] = True
        with self.assertRaises(ValueError):
            report(rows)
