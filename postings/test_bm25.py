from contextlib import closing
import unittest

from postings.bm25 import Ranker
from search.lexical import retrieve
from search.ranking import open_fts


class RankTests(unittest.TestCase):
    def test_parity(self):
        for pages in ([], [""], ["cat", "dog", "dogs run", "Dogs run", "Running"],
                      ["Café", "CAFE", "cafe café", "sky", ""]):
            with closing(open_fts()) as db:
                db.executemany("INSERT INTO docs VALUES (0, ?, ?)", enumerate(pages))
                db.commit()
                index = Ranker(db)
                for q in ("dog", "dog DOG", "running dog", "notfound", "café", "???", "sky cafe"):
                    expected = retrieve(db, q, 3)
                    for engine in ("python", "blood"):
                        self.assertEqual(index.retrieve(q, engine), expected)
                self.assertFalse(db.in_transaction)
                with self.assertRaises(ValueError):
                    index.retrieve("two_words")
                with self.assertRaises(ValueError):
                    index.retrieve("cat", "wrong")

    def test_snapshot_retains_fts_row_order_and_duplicate_term_weight(self):
        with closing(open_fts()) as db:
            db.executemany("INSERT INTO docs(rowid,path,start,body) VALUES (?,0,0,?)",
                           [(19, "cat"), (3, "run"), (11, "running"), (9, "cat cat")])
            db.commit()
            index = Ranker(db)
            for question in ("run", "run cat cat", "running running cat", "run cat"):
                expected = retrieve(db, question, 3)
                for engine in ("python", "blood"):
                    self.assertEqual(index.retrieve(question, engine), expected)
            db.execute("DELETE FROM docs")
            self.assertEqual(index.retrieve("run"), [(0, 0, "run"), (0, 0, "running")])
            self.assertEqual(Ranker(db).retrieve("run"), [])
