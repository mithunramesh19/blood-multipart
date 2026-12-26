import unittest

from search.adaptive import width
from search.heldout import corpus


class AdaptiveTests(unittest.TestCase):
    def test_narrow_only_on_clear_lead(self):
        self.assertEqual(width([-8, -5, -1], 0.25), 1)
        self.assertEqual(width([-8, -6, -1], 0.25), 3)
        self.assertEqual(width([-8, -8, -1], 0.25), 3)
        self.assertEqual(width([-80, -50, -10], 0.25), 1)

    def test_fresh_questions_exclude_all_previous_ids(self):
        docs, original = corpus()
        same_docs, fresh = corpus(sample=slice(4, 12))
        self.assertEqual(docs, same_docs)
        ids = {c["id"] for c in fresh if c["fold"] == "test"}
        self.assertEqual(len(ids), 192)
        self.assertTrue(ids.isdisjoint(c["id"] for c in original))

    def test_check_rejects_wrong_width_or_changed_answer(self):
        from search.adaptive import check
        from search.cutoff import score

        docs = ["Rome Lima Bern"]
        case = dict(id="demo", doc=0, gold=[(0, "Rome")])
        hits = [(0, 0, "Rome"), (0, 5, "Lima"), (0, 10, "Bern")]
        one = score(case, hits[:1], hits[0], 1)
        three = score(case, hits, hits[1], 3)
        result = dict(one=one, three=three, adaptive=dict(one, ms=2))
        check(result, docs, case, hits, [-8, -5, -1], 0.25)
        with self.assertRaises(ValueError):
            check(result, docs, case, hits, [-8, -7, -1], 0.25)
        result["adaptive"] = score(case, hits, hits[0], 3)
        with self.assertRaisesRegex(ValueError, "citation differs"):
            check(result, docs, case, hits, [-8, -7, -1], 0.25)

    def test_scored_retrieval_preserves_ranked_passages(self):
        from contextlib import closing
        from search.adaptive import passages
        from search.ranking import Ranking

        docs = ["# A\nred red red\n# B\nred dog\n# C\nred bird"]
        with closing(Ranking(docs, "both")) as index:
            hits, scores = passages(index, dict(question="red"))
            self.assertEqual(hits, index.results("red")["bm25"])
            self.assertEqual(len(scores), 3)
            self.assertLess(scores[0], scores[1])
            self.assertEqual(scores[1], scores[2])
