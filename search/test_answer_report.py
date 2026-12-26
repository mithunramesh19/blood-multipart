from contextlib import redirect_stdout
from io import StringIO
import unittest

from search.answer_report import summarize
from search.heldout import corpus


class AnswerReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cases = corpus()
        rows = []
        for i, case in enumerate([c for c in cases if c["fold"] == "test"][::4]):
            offset, answer = case["gold"][0]
            for parser, scale in [("python", 2), ("blood", 1)]:
                rows.append(dict(id=case["id"], parser=parser, pass_no=1,
                                 doc=case["doc"], offset=offset if i else 0,
                                 length=len(answer), correct=bool(i),
                                 upload_ms=scale, index_ms=2 * scale, reader_ms=3 * scale,
                                 total_ms=6 * scale))
        cls.rows = rows + [dict(row, pass_no=2) for row in reversed(rows)]

    def test_reversed_pairs_and_misses(self):
        with redirect_stdout(StringIO()) as out:
            summarize(self.rows)
        lines = out.getvalue().splitlines()[1:]
        self.assertEqual(len(lines), 6)
        for line in lines:
            number, label, *values = line.split()
            n = {"success": 23, "all": 24, "miss": 1}[label]
            self.assertEqual(list(map(float, values)), [n, 12, 6, 2, n, 2, 4, 6, 1, 2, 3])

    def test_changed_prediction_on_second_pass(self):
        rows = self.rows.copy()
        for i in (-1, -2):
            rows[i] = dict(rows[i], offset=1)
        with self.assertRaisesRegex(ValueError, "Different predictions"):
            summarize(rows)

    def test_reject_incomplete_or_reordered(self):
        for rows in (self.rows[:-1], self.rows[::-1], self.rows[:48] * 2):
            with self.assertRaises(ValueError):
                summarize(rows)

    def test_reject_bad_citation_or_measurement(self):
        for change in (dict(correct=True), dict(offset=1), dict(offset=-1),
                       dict(doc=2), dict(length=0), dict(length=10**8),
                       dict(correct=0), dict(answer="private"), dict(total_ms=7),
                       dict(upload_ms=-1, total_ms=9), dict(index_ms=float("nan")),
                       dict(total_ms=float("inf"), reader_ms=float("inf"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                summarize([dict(self.rows[0], **change), *self.rows[1:]])
