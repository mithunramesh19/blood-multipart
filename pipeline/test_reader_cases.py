import unittest

from pipeline.reader_cases import groups
from pipeline.unanswerable import source_passages
from pipeline.unseen import cohort


class Cases(unittest.TestCase):
    def test_disjoint_prompts_and_closed_negative_contexts(self):
        _, old = cohort(slice(6))
        def normalize(q):
            return " ".join(q["question"].casefold().split())

        source = source_passages()
        positives, removed, impossible = {}, [], set()
        seen = set(map(normalize, old))
        known = {r["id"] for r in old}
        for name, docs, cases in groups():
            for case in cases:
                if name == "removed":
                    original, volumes = positives[case["id"]]
                    self.assertEqual(case, original)
                    self.assertEqual(docs, [volumes[1 - case["doc"]]])
                    removed.append(case["id"])
                    self.assertTrue(all(t.casefold() not in docs[0].casefold()
                                        for _, t in case["gold"]))
                    continue
                self.assertNotIn(normalize(case), seen)
                self.assertNotIn(case["id"], known)
                seen.add(normalize(case))
                known.add(case["id"])
                if name == "impossible":
                    impossible.add(case["id"])
                    self.assertEqual(len(cases), 1)
                    self.assertEqual(docs, [source[case["id"]][2]])
                    self.assertEqual(case["gold"], [])
                else:
                    positives[case["id"]] = case, docs
                    self.assertTrue(all(docs[case["doc"]].startswith(t, a)
                                        for a, t in case["gold"]))
        self.assertEqual(impossible, set(source))
        self.assertEqual((len(removed), len(set(removed))), (76, 76))
        self.assertEqual(len(known), 288 + 96 + 48)
