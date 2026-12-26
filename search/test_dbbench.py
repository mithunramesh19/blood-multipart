import unittest

from search.dbbench import terms_query, verify_rows


class DatabaseTests(unittest.TestCase):
    def test_plain_terms(self):
        self.assertEqual(terms_query("alpha & (snow's)! 雪"), "'alpha' | 'snow' | 's' | '雪'")
        self.assertFalse(terms_query("!!!"))

    def test_reject_wrong_offsets_and_dropped_rows(self):
        rows = [(0, 1, "alpha"), (1, 2, "beta")]
        for bad in (rows[:1], rows[::-1], [(0, 0, "alpha"), rows[1]]):
            with self.assertRaises(ValueError):
                verify_rows(rows, bad)
