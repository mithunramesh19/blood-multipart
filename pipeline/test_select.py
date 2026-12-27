from unittest import TestCase
from unittest.mock import Mock

import numpy as np

from pipeline.select_reader import decide, local_margin
from search.reader import Window


def example(rank, scores):
    return Window(rank, rank - 1, 7, "ABC"[:len(scores)],
                  [(i, i+1) for i in range(len(scores))],
                  np.array(scores, dtype=float), np.zeros(len(scores)))


class Selection(TestCase):
    def test_offset_shift_cannot_promote_ambiguous_window(self):
        reader = Mock()
        for shift in (-100, 100):
            reader.windows.return_value = [example(1, [shift+8, shift+7]), example(2, [2, 6])]
            self.assertEqual(decide(reader, "q", [], "margin"), ((1, 8, "B"), 4))

    def test_overlapping_competitor_is_not_a_disjoint_rival(self):
        w = example(1, [4, 3, 0])
        w.ends[:] = [1, 4, 2]
        # AB has score 8. B overlaps it. C scores 2.
        self.assertEqual(local_margin(w), ((0, 7, "AB"), 6))

    def test_no_rival_and_threshold_equality(self):
        reader = Mock()
        reader.windows.return_value = [example(1, [5])]
        self.assertEqual(decide(reader, "q", [], "selective", .1), (None, 0))
        reader.windows.return_value = [example(1, [5, 2]), example(2, [3, 0])]
        self.assertEqual(decide(reader, "q", [], "selective", 3), ((0, 7, "A"), 3))
        self.assertEqual(decide(reader, "q", [], "selective", 3.1), (None, 3))
        reader.windows.return_value = []
        self.assertEqual(decide(reader, "q", [], "selective", 0), (None, None))

    def test_nonfinite_rival_cannot_create_false_confidence(self):
        for invalid in (float("nan"), float("-inf"), float("inf")):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                local_margin(example(1, [3, invalid]))

    def test_strict_occurrence_and_no_answer_are_distinct(self):
        from pipeline.reader_eval import classify

        case = dict(doc=1, gold=[(7, "Paris")])
        exact = (1, 7, "Paris")
        self.assertEqual(classify("answerable", case, exact), "correct")
        for shifted in ((0, 7, "Paris"), (1, 7, "Par"), (1, 0, "Paris")):
            self.assertEqual(classify("answerable", case, shifted), "wrong")
        for group in ("impossible", "removed"):
            self.assertEqual(classify(group, case, exact), "wrong")
            self.assertEqual(classify(group, case, None), "abstained")

    def test_shared_window_replay_matches_live_policies(self):
        from pipeline.reader_eval import THRESHOLD, selections
        from search.reader import Reader

        reader = Reader()
        question = "What is the capital of France?"
        for hits in ([], [(0, 0, "Unrelated text."), (1, 9, "The capital of France is Paris.")]):
            replay, _ = selections(list(reader.windows(question, hits)))
            for policy, span in replay.items():
                self.assertEqual(decide(reader, question, hits, policy, THRESHOLD)[0], span)
