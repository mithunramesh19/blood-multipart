import unittest
from pathlib import Path

from search.heldout import corpus, split as reference


@unittest.skipUnless(Path(__file__).with_name("libsplit.so").exists(), "build with sh search/build_split.sh")
class NativeSplitTests(unittest.TestCase):
    def check(self, text, words, overlap, headings):
        from search.blood_split import split
        self.assertEqual(list(split(text, words, overlap, headings)),
                         list(reference(text, words, overlap, headings)))

    def test_heldout_offsets(self):
        docs, _ = corpus()
        for doc in docs:
            for headings in (True, False):
                for overlap in (0, 32):
                    self.check(doc, 128, overlap, headings)

    def test_heading_boundaries_and_overlap(self):
        for text in ("", "# a\n## b\n# c\n", "one two\n# end", "a b c d e f",
                     "a b c d\n### t", " # space\n####### not\n######\tend",
                     "# x\n" * 500, "a b c d e f g\n#y\n\n##\u00a0z"):
            for width in (1, 2, 3, 4, 8, 128):
                for overlap in range(min(width, 4)):
                    for headings in (True, False):
                        self.check(text, width, overlap, headings)

    def test_unicode_whitespace(self):
        text = "".join(f"雪{chr(i)}🌍" for i in range(0x3100) if chr(i).isspace())
        self.check(text + " \x00a\u200bb\ud800", 4, 1, True)

    def test_bad_overlap(self):
        from search.blood_split import split
        for overlap in (-1, 8):
            with self.assertRaises(ValueError):
                list(split("abc", 8, overlap))

    def test_report_rejects_missing_and_reordered_pairs(self):
        import json
        from search.split_bench import report

        rows = list(map(json.loads, Path(__file__).with_name("splits.jsonl").read_text().splitlines()))
        for invalid in (rows[:-1], [rows[1], rows[0], *rows[2:]], [dict(rows[0], order=[]), *rows[1:]]):
            with self.assertRaises(ValueError):
                report(invalid)
