import unittest
from unittest.mock import Mock, patch

from search.cutoff import measure, selected, validate


class CutoffTests(unittest.TestCase):
    def test_excludes_latency_cases(self):
        cases = [dict(id=i, fold="test") for i in range(96)]
        self.assertEqual([c["id"] for c in selected(cases)], [i for i in range(96) if i % 4])

    def test_independent_calls_and_citations(self):
        docs = ["Rome Paris Lima"]
        hits = [(0, 0, "Rome"), (0, 5, "Paris"), (0, 11, "Lima")]
        case = dict(id="x", question="Where?", doc=0, gold=[(5, "Paris")])
        reader = Mock()
        reader.answer.side_effect = hits[:2]
        with patch("search.cutoff.perf_counter", side_effect=[1, 2, 3, 5]):
            one = measure(reader, docs, case, hits[:1])
            three = measure(reader, docs, case, hits)
        self.assertEqual([one["ms"], three["ms"]], [1000, 2000])
        self.assertFalse(one["correct"] or one["evidence"])
        self.assertTrue(three["correct"] and three["evidence"])
        for invalid in (dict(one, correct=True), dict(one, evidence=True),
                        dict(one, ms=0), dict(one, offset=5, length=5), dict(one, k=3)):
            with self.assertRaises(ValueError):
                validate(invalid, docs, case, hits[:1])

    def test_scoring_starts_after_timer_stops(self):
        docs = ["Paris"]
        hits = [(0, 0, "Paris")]
        case = dict(id="demo", question="Where?", doc=0, gold=[(0, "Paris")])
        reader = Mock()
        reader.answer.return_value = hits[0]
        events = []

        def tick():
            events.append("clock")
            return len(events)

        with patch("search.cutoff.perf_counter", side_effect=tick), \
                patch("search.cutoff.score", side_effect=lambda *args: events.append("score")):
            measure(reader, docs, case, hits)
        self.assertEqual(events, ["clock", "clock", "score"])
