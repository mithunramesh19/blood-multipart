from contextlib import closing
import unittest

from search.heldout import split
from search.lexical import retrieve
from search.ranking import Ranking
from search.reuse import Reusable


class ReuseTests(unittest.TestCase):
    def test_refresh_and_remove_preserve_rebuild_results_and_ties(self):
        with closing(Reusable(split)) as index:
            for docs, changed in [
                (["oldterm " * 250, "same"], 2),
                (["oldterm " * 250, "same"], 0),
                (["same", "same"], 1),
                (["雪 newterm"], 2),
                ([], 1),
            ]:
                self.assertEqual(index.refresh(docs), changed)
                with closing(Ranking(docs, "both")) as fresh:
                    for term in ("oldterm", "same", "newterm"):
                        self.assertEqual(retrieve(index.db, term, 10), retrieve(fresh.db, term, 10))

    def test_failure_rolls_back_text_and_index(self):
        with closing(Reusable(split)) as index:
            index.refresh(["alpha", "beta"])
            with self.assertRaises(TypeError):
                index.refresh([None])
            with self.assertRaises(UnicodeEncodeError):
                index.refresh(["new", "bad\ud800"])
            self.assertEqual(index.refresh(["alpha", "beta"]), 0)
            self.assertEqual(retrieve(index.db, "alpha"), [(0, 0, "alpha")])
            self.assertEqual(retrieve(index.db, "beta"), [(1, 0, "beta")])
