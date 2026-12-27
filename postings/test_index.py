from array import array
from random import Random
import unittest

from postings.index import encode, native, python_index


class IndexTests(unittest.TestCase):
    def test_repeated_tokens_unicode_and_empty_passages(self):
        words, pairs = encode(["Café café", "", "CAFÉ sky", "sky"])
        self.assertEqual(words, {"café": 0, "sky": 1})
        self.check(pairs, 3, [[0, 2], [2, 3], []])

    def test_empty_and_skewed(self):
        self.check(array('Q'), 0, [])
        rng = Random(903)
        docs = [[rng.randrange(17) for _ in range(rng.randrange(30))] for _ in range(314)]
        pairs = array('Q')
        for i, row in enumerate(docs):
            for token in set(row):
                pairs.extend((token, i))
        self.check(pairs, 17, [[i for i, row in enumerate(docs) if j in row] for j in range(17)])

    def check(self, pairs, terms, expected):
        self.assertEqual(python_index(pairs, terms), expected)
        for profile in ("release", "size"):
            lookup = native(profile)(pairs, terms)
            self.assertEqual([list(lookup(i)) for i in range(terms)], expected)

    def test_invalid_pairs(self):
        build = native("release")
        for data in ([0], [1, 0], [0, 2, 0, 1]):
            with self.assertRaises(ValueError):
                build(array('Q', data), 1)
