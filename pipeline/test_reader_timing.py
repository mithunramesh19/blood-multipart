"""Test paired trials, citation equivalence and a real cold / reopen cycle."""
from collections import Counter
import unittest

from pipeline.reader_timing import measure, schedule, verify
from pipeline.select_reader import POLICIES
from search.reader import Reader


class TimingTests(unittest.TestCase):
    def test_order_balance(self):
        cells, before = Counter(), Counter()
        for reverse in (False, True):
            positions = {}
            for trial, slot, case, policy, engine in schedule(range(8), reverse):
                cells[trial, engine, policy, slot] += 1
                positions[case, trial, policy, engine] = slot
            for (case, trial, policy, engine), slot in positions.items():
                if engine == "python" and slot < positions[case, trial, policy, "blood"]:
                    before[case, policy] += 1
        self.assertEqual(len(cells), 3 * 2 * len(POLICIES) * 8)
        self.assertEqual(set(cells.values()), {2})
        self.assertEqual(len(before), 8 * len(POLICIES))
        self.assertEqual(set(before.values()), {3})

    def test_reference_drift(self):
        ref = dict(group="answerable", id="demo", predictions=dict(margin=[0, 0, "A"]),
                   gap=1.0, hits=[])
        valid = dict(hits=[], gap=1.0, span=(0, 0, "A"))
        for delta in (dict(span=(0, 1, "A")), dict(hits=[(0, 0, "A")]), dict(gap=0.0)):
            with self.subTest(delta=delta), self.assertRaisesRegex(ValueError, "drift"):
                verify({**valid, **delta}, ref, "margin")

    def test_snapshot_by_id(self):
        reader = Reader()
        for engine in ("python", "blood"):
            cold, warm = measure(reader, ["🧭 The capital of France is Paris."],
                                 "What is the capital of France?", engine, "raw")
            self.assertTrue(cold["built"])
            self.assertFalse(warm["built"])
            self.assertEqual(warm["build_ns"], 0)
            self.assertEqual(cold["snapshot"], warm["snapshot"])
            self.assertEqual(cold["hits"], warm["hits"])
            for row in (cold, warm):
                self.assertEqual(row["span"], (0, 27, "Paris"))
                self.assertEqual(row["total_ns"], sum(row[s + "_ns"]
                                 for s in ("build", "search", "reader", "cite")))
