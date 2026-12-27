from contextlib import closing
import unittest
from postings.index import encode, native
from postings.rare import calibrate, selective
from search.ranking import open_fts


class RareTests(unittest.TestCase):
    def test_common_only_falls_back_and_rare_term_filters(self):
        rows = [(0, 0, "Red"), (0, 4, "red"), (1, 0, "blue red")]
        vocab, pairs = encode(row[2] for row in rows)
        postings = native("release")(pairs, len(vocab))
        with closing(open_fts()) as db:
            db.executemany("INSERT INTO docs VALUES (?, ?, ?)", rows)
            self.assertEqual(selective(db, "red", vocab, postings, 1), (rows, None))
            self.assertEqual(selective(db, "red blue", vocab, postings, 1), (rows[2:], 1))
            self.assertEqual(selective(db, "missing", vocab, postings, 1), ([], None))

    def test_calibrate_honors_budget_and_falls_back(self):
        lookup = [[0], list(range(4)), list(range(12))].__getitem__
        vocab = dict(one=0, four=1, dozen=2)
        _, limit = calibrate(["one four dozen"], vocab, lookup, 100)
        self.assertEqual(limit, 10)
        _, limit = calibrate(["unknown"], vocab, lookup, 100)
        self.assertEqual(limit, 0)
