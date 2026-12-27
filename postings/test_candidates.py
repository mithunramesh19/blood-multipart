from contextlib import closing
import unittest

from postings.index import encode, native
from postings.candidates import filtered
from search.lexical import retrieve
from search.ranking import open_fts


class FilterTests(unittest.TestCase):
    def test_stemming_can_remove_evidence(self):
        rows = [(0, 0, "Running"), (0, 9, "rain"), (1, 0, "Rain")]
        vocab, pairs = encode(row[2] for row in rows)
        postings = native("release")(pairs, len(vocab))
        with closing(open_fts()) as db:
            db.executemany("INSERT INTO docs VALUES (?, ?, ?)", rows)
            self.assertEqual(retrieve(db, "run", 3), rows[:1])
            self.assertEqual(filtered(db, "run", vocab, postings), ([], 0))
            self.assertEqual(filtered(db, "RAIN", vocab, postings), (rows[1:], 2))
            self.assertEqual(filtered(db, "???", vocab, postings), ([], 0))
