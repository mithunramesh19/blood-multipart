from random import Random
import unittest

from postings.encoder import encode
from postings.index import encode as reference


class EncoderTests(unittest.TestCase):
    def check(self, docs):
        expected, pairs = reference(docs)
        actual, ids = encode(iter(docs))
        self.assertEqual(list(actual.items()), list(expected.items()))
        self.assertEqual(ids, pairs)

    def test_boundaries_and_duplicates(self):
        for docs in ([], [""], ["..."], ["abc ABC abc", "", "abc", "a\0b", "__ 1_2"]):
            self.check(docs)

    def test_unicode_casefold_and_categories(self):
        self.check(["Straße STRASSE", "İ i\u0307", "café café", "a\ud800b", "雨🙂雪",
                    "१Ⅱ ³_ ς Σ σ", "Øresund—Łódź", "ไทย", "İ".lower() + "x"])

    def test_random_codepoints_and_dense_vocabulary(self):
        rng = Random(82)
        self.check(["".join(chr(rng.randrange(0x110000)) for _ in range(100)) for _ in range(120)])
        self.check([" ".join(f"t{i}" for i in range(12000))] * 2)
        self.check(["a"] * 4096)  # Force pair buffer retries with one term.
