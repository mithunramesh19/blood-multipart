import unittest

from pipeline.reader_cases import groups
from pipeline.unseen import cohort


class Cases(unittest.TestCase):
    def test_disjoint_prompts_and_closed_negative_contexts(self):
        _, old = cohort(slice(6))
        normalize = lambda q: " ".join(q["question"].casefold().split())
        seen = set(map(normalize, old))
        known = {r["id"] for r in old}
        for name, docs, cases in groups():
            for case in cases:
                if name == "removed":
                    self.assertTrue(all(t.casefold() not in docs[0].casefold()
                                        for _, t in case["gold"]))
                    continue
                self.assertNotIn(normalize(case), seen)
                self.assertNotIn(case["id"], known)
                seen.add(normalize(case))
                known.add(case["id"])
                if name == "impossible":
                    self.assertEqual((len(docs), case["gold"]), (1, []))
                else:
                    self.assertTrue(all(docs[case["doc"]].startswith(t, a)
                                        for a, t in case["gold"]))
        self.assertEqual(len(known), 288 + 96 + 48)
