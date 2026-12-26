import unittest

from search.heldout import corpus, split


class HeldoutTests(unittest.TestCase):
    def test_split_preserves_offsets_and_short_tail(self):
        text = "one two three four five six"
        self.assertEqual([text[a:b] for a, b in split(text, 4, 2)],
                         ["one two three four", "three four five six"])
        with self.assertRaises(ValueError):
            list(split(text, 4, 4))

    def test_heading_resets_overlap(self):
        text = "# A\n雪 one\n## B\ntwo three"
        self.assertEqual([text[a:b] for a, b in split(text, 8, 2, True)],
                         ["# A\n雪 one", "## B\ntwo three"])

    def test_cohorts_are_disjoint_and_labels_resolve(self):
        docs, cases = corpus()
        self.assertEqual(len(set(c["id"] for c in cases)), 192)
        for fold in ("dev", "test"):
            self.assertEqual(sum(c["fold"] == fold for c in cases), 96)
        for c in cases:
            for pos, answer in c["gold"]:
                self.assertEqual(docs[c["doc"]][pos:pos + len(answer)], answer)

    def test_hit_requires_exact_volume_and_complete_span(self):
        from search.ranking import rank
        case = dict(doc=1, gold=[(5, "Tokyo")])
        self.assertEqual(rank(case, [(0, 5, "Tokyo"), (1, 5, "Tok"), (1, 4, " Tokyo")]), 3)
        self.assertIsNone(rank(case, [(1, 6, "Tokyo")]))
