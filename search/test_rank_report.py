from pathlib import Path
import unittest

from search.rank_report import check, read, winner


class RankReportTests(unittest.TestCase):
    def setUp(self):
        self.rows = read(Path(__file__).with_name("dev.jsonl"))
        self.ids = set(self.rows[0]["ranks"])

    def test_development_choice(self):
        check(self.rows, "dev", self.ids)
        self.assertEqual(winner(self.rows), ("both", "bm25"))

    def test_missing_duplicate_or_wrong_fold(self):
        for rows in (self.rows[:-1], [self.rows[1], *self.rows[1:]],
                     [dict(self.rows[0], fold="test"), *self.rows[1:]]):
            with self.assertRaises(ValueError):
                check(rows, "dev", self.ids)

    def test_invalid_totals_ids_and_ranks(self):
        row = self.rows[0]
        ranks = row["ranks"].copy()
        qid = next(q for q in ranks if ranks[q] == 1)
        ranks.pop(qid)
        for change in (dict(top1=0), dict(top3=0), dict(passages=1),
                       dict(ranks={**ranks, "other": 1}),
                       *(dict(ranks={**ranks, qid: bad}) for bad in (True, 1.0, 0, 4))):
            with self.assertRaises(ValueError):
                check([dict(row, **change), *self.rows[1:]], "dev", self.ids)

    def test_duplicate_json_key(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "ranks.jsonl"
            path.write_text('{"ranks":{"q":1,"q":2}}')
            with self.assertRaises(ValueError):
                read(path)

    def test_ties_prefer_top_one_then_smaller_index_then_first_setting(self):
        a, b = self.rows[:2]
        tied = dict(b, top1=a["top1"], top3=a["top3"])
        self.assertEqual(winner([a, tied]), ("fixed", "bm25"))
        self.assertEqual(winner([a, dict(tied, passages=1)]), ("fixed", "vector"))
        self.assertEqual(winner([a, dict(tied, top1=0, passages=1)]), ("fixed", "bm25"))
