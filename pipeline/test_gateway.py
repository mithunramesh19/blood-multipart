from contextlib import redirect_stdout
from io import StringIO
import unittest

from pipeline.gateway import ARMS, cited, report


class GatewayTests(unittest.TestCase):
    def test_citation_requires_labeled_offset_and_exact_text(self):
        docs = ["東京 is 東京", "東京"]
        case = dict(doc=0, gold=[(6, "東京")])
        self.assertTrue(cited(docs, case, 0, 6, "東京"))
        self.assertFalse(cited(docs, case, 0, 0, "東京"))
        self.assertFalse(cited(docs, case, 1, 0, "東京"))
        for args in [(0, -2, "東京"), (0, 1, "東京"), (-1, 0, "東京"), (1, 0, "")]:
            with self.assertRaises(ValueError):
                cited(docs, case, *args)

    def test_replay_rejects_missing_or_changed_results(self):
        docs = ["sample", "unused"]
        case = dict(id="q", doc=0, gold=[(0, "sample")])
        rows = [dict(parser=a, splitter=b, id="q", doc=0, offset=0, answer="sample",
                     passages=2, correct=True, upload_ms=1, split_ms=1, query_ms=1,
                     index_ms=1, reader_ms=1, total_ms=7, cpu_ms=6, peak_rss_kib=6000,
                     minor_faults=1) for a, b in ARMS]
        with redirect_stdout(StringIO()):
            report(rows, docs, [case])
            for bad in [rows[:-1], rows + rows[:1], [rows[1]] + rows[1:]]:
                with self.assertRaises(ValueError):
                    report(bad, docs, [case])
            for change in [dict(offset=1), dict(correct=False), dict(total_ms=0),
                           dict(reader_ms=float("nan")), dict(passages=3)]:
                with self.assertRaises(ValueError):
                    report([rows[0] | change] + rows[1:], docs, [case])
