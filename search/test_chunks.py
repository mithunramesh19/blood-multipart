import unittest

from search.chunks import passages


class PassageTests(unittest.TestCase):
    def test_source_offsets_survive_repeated_and_unicode_words(self):
        text = "  café\n雪   café\t雪 end "
        spans = list(passages(text, 2))
        self.assertEqual([text[a:b] for a, b in spans], ["café\n雪", "café\t雪", "end"])
        self.assertEqual(spans[-1], (18, 21))

    def test_complete_batch_has_no_empty_tail(self):
        self.assertEqual(list(passages("one two", 2)), [(0, 7)])
        self.assertEqual(list(passages("  \n")), [])
        with self.assertRaises(ValueError):
            list(passages("one", 0))
