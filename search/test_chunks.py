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

    def test_same_spans_as_word_scanner(self):
        from random import Random
        from search.chunks import word_spans

        rng = Random(42)
        texts = ["", " " * 100000, "x" * 100000, "a " * 128, "a " * 129]
        for n in (1, 127, 128, 129, 256, 257, 4097):
            texts.append("".join(rng.choice(["雪", "café", "🌍", "a-b", "a\x00b"]) +
                                 rng.choice([" ", "\t", "\r\n", "\u2003"]) for _ in range(n)))
        for text in texts:
            for width in (1, 2, 7, 128, 129):
                self.assertEqual(list(passages(text, width)), list(word_spans(text, width)))

    def test_float_width_is_rejected(self):
        with self.assertRaises(TypeError):
            list(passages("example", 128.0))
