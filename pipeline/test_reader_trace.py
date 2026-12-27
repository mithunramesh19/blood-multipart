import unittest

import numpy as np

from pipeline.reader_trace import diagnose
from search.reader import Window


class TraceTests(unittest.TestCase):
    def test_one_bad_decision_at_a_time(self):
        docs = ["ABC", "D"]
        hits = [(0, 0, docs[0]), (1, 0, docs[1])]
        case = dict(id="a", doc=0, gold=[(1, "B")])
        window = Window(1, 0, 0, "ABC", [(0, 1), (1, 2), (2, 3)],
                        np.array([0, 1, 0]), np.array([0, 1, 0]))
        rival = Window(2, 1, 0, "D", [(0, 1)], np.array([2]), np.array([2]))
        self.assertEqual(diagnose(docs, case, hits, [window])["stage"], "exact")
        self.assertEqual(diagnose(docs, case, hits, [window, rival])["stage"], "lost_across_windows")
        window.starts[0] = 3
        self.assertEqual(diagnose(docs, case, hits, iter([window, rival]))["stage"], "lost_in_window")
        window.offsets = [(0, 2), (2, 3)]
        window.starts = window.ends = np.array([1, 0])
        self.assertEqual(diagnose(docs, case, hits, [window])["stage"], "not_representable")
        rival.rank = 1
        self.assertEqual(diagnose(docs, case, [hits[1]] * 3 + [hits[0]], [rival])["stage"],
                         "outside_top_three")
