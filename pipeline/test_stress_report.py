from contextlib import redirect_stdout
from io import StringIO
import unittest

from pipeline.stress_report import report


class StressReportTests(unittest.TestCase):
    def setUp(self):
        self.docs = ["Paris", "Rome"]
        self.cases = []
        self.baseline = []
        self.rows = []
        for i in range(48):
            case = dict(id=str(i), doc=0, gold=[(0, "Paris")])
            self.cases.append(case)
            for engine in ("python", "blood"):
                result = dict(id=str(i), doc=i%2, offset=0, answer=self.docs[i%2], correct=i%2==0)
                for parser in ("python", "blood"):
                    self.baseline.append(dict(result, parser=parser, splitter=engine))
                for phase in ("cold", "restarted"):
                    self.rows.append(dict(result, phase=phase, engine=engine, producer=i%2,
                        worker="localhost", instance=phase+str(i%2), built=i==0 and phase=="cold",
                        key="content-"+engine, retries=0, upload_ms=1, snapshot_ms=1,
                        query_ms=1, reader_ms=1, peak_rss_kib=1024, total_ms=5,
                        started_ns=10**18+i*10**7+(phase=="restarted")*10**10))

    def replay(self, rows):
        output = StringIO()
        with redirect_stdout(output):
            report(rows, self.docs, self.cases, self.baseline)
        return output.getvalue()

    def test_unordered_same_hostname(self):
        self.assertIn("restarted", self.replay(self.rows[::-1]))

    def test_invalid_observation(self):
        for change in (dict(producer=True), dict(built=False), dict(key="changed"),
                       dict(instance="third"), dict(correct=False), dict(offset=1),
                       dict(total_ms=3), dict(retries=-1), dict(retries=1), dict(started_ns=0),
                       dict(retries=5, total_ms=5010),
                       dict(query_ms=float("nan")), dict(doc=1, answer="Rome", correct=False)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.replay([self.rows[0] | change, *self.rows[1:]])
        with self.assertRaises(ValueError):
            self.replay(self.rows[1:])
        with self.assertRaises(ValueError):
            self.replay([self.rows[1], *self.rows[1:]])

    def test_no_overlap_or_no_restart(self):
        for key, value in (("started_ns", 10**18+10**9), ("instance", "cold0")):
            with self.assertRaises(ValueError):
                self.replay([r | {key: value} if r["producer"] == 0 else r for r in self.rows])

    def test_fail_if_consistent_arms_change_the_baseline_answer(self):
        for row in self.rows:
            if row["id"] == "0":
                row.update(doc=1, answer="Rome", correct=False)
        with self.assertRaises(ValueError):
            self.replay(self.rows)

    def test_key_collision_or_rebuild(self):
        with self.assertRaises(ValueError):
            self.replay([r | {"key": "shared"} for r in self.rows])
        with self.assertRaises(ValueError):
            self.replay([r | {"built": True} if r["phase"] == "restarted" else r
                         for r in self.rows])

    def test_drift_names_the_case_without_printing_an_answer(self):
        # Both spans resolve. Only the first is the frozen reader prediction.
        self.rows[1].update(doc=1, answer="Rome", correct=False)
        with self.assertRaisesRegex(ValueError, r"id=0 phase=restarted engine=python") as failure:
            self.replay(self.rows)
        message = str(failure.exception)
        self.assertIn("expected=(0, 0, 5) actual=(1, 0, 4)", message)
        self.assertNotIn("Rome", message)
        self.assertNotIn("Paris", message)
