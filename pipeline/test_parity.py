import unittest

from pipeline.parity import compare


class DeploymentTests(unittest.TestCase):
    def test_detect_shared_regression_but_ignore_timing(self):
        row = dict(id="1", parser="blood", splitter="python", doc=0, offset=3,
                   answer="blue", correct=True, passages=5, total_ms=70)
        compare([row], [dict(row, total_ms=95)])
        for key in ("offset", "answer", "correct", "passages"):
            with self.assertRaises(ValueError):
                compare([row], [{**row, key: None}])
        with self.assertRaises(ValueError):
            compare([row], [])
