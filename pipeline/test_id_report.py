from contextlib import redirect_stdout
from io import StringIO
import json
import unittest

from pipeline.id_report import report


class IDReportTests(unittest.TestCase):
    def setUp(self):
        self.docs = ["Paris", "東京"]
        self.cases, self.baseline, self.rows = [], [], []

        def record(phase, engine, mode, i):
            # Frozen v2 IDs for the ordered UTF-8 documents above.
            key = {
                "python": "9d78a5d3eebb04c1bead10c25b759b2257565d54c841ac569a7a1b999f29c13d",
                "blood": "6facac2b694a23f768fd3676f8e755347f0c2e649a2b1fd1e9b541b257c6f1f6",
            }[engine]
            slot = (i // 2) * 4 + (len(self.rows) - 2) % 4
            data = dict(phase=phase, mode=mode, engine=engine, snapshot_id=key,
                        producer=i % 2, worker="host", instance=phase + str(i % 2),
                        peak_rss_kib=512, snapshot_ms=1, total_ms=5,
                        upload_ms=0 if mode == "id" else 1, upload_bytes=0 if mode == "id" else 11,
                        started_ns=10**18 + (phase == "restarted")*10**10 + (slot+2)*10**7)
            payload = dict(docs=self.docs, splitter=engine)
            if mode == "publish":
                data.update(built=True, started_ns=10**18 + len(self.rows)*10**7)
            else:
                data.update(self.baseline[i], query_ms=1, reader_ms=1)
                if mode == "id":
                    payload = dict(snapshot_id=key)
                else:
                    data["built"] = False
                payload["question"] = "Où?"
            data["request_bytes"] = len(json.dumps(payload, ensure_ascii=False,
                                                   separators=(",", ":")).encode())
            self.rows.append(data)

        for engine in ("blood", "python"):
            record("cold", engine, "publish", 0)
        for i in range(48):
            self.cases.append(dict(id=str(i), doc=0, gold=[(0, "Paris")], question="Où?"))
            self.baseline.append(dict(id=str(i), parser="python", splitter="python",
                                      doc=i%2, offset=0, answer=self.docs[i%2], correct=i%2 == 0))
            for phase in ("cold", "restarted"):
                for engine in ("blood", "python"):
                    for mode in ("id", "resend"):
                        record(phase, engine, mode, i)

    def run_report(self, rows):
        out = StringIO()
        with redirect_stdout(out):
            report(rows, self.docs, self.cases, self.baseline)
        return out.getvalue()

    def test_complete_unordered(self):
        text = self.run_report(self.rows[::-1])
        self.assertIn("restarted", text)
        self.assertIn("cold id python 24 0 1.0", text)
        self.assertIn("python id 97 11 ", text)
        self.assertIn("blood resend 96 1056 ", text)

    def test_incomplete_or_tampered(self):
        for bad in (self.rows[1:], self.rows[:-1], self.rows + self.rows[:1],
                    [self.rows[1], *self.rows[1:]]):
            with self.assertRaises(ValueError):
                self.run_report(bad)
        for i, change in [(0, dict(built=False)), (0, dict(snapshot_id="a"*64)),
                          (0, dict(started_ns=10**18+10**9)), (1, dict(upload_bytes=0)),
                          (2, dict(upload_ms=1)), (2, dict(request_bytes=5)),
                          (2, dict(correct=False)), (2, dict(instance="unexpected")),
                          (2, dict(snapshot_id="d"*64)), (2, dict(producer=True)),
                          (2, dict(retries=1)), (2, dict(total_ms=1)),
                          (3, dict(doc=1, answer="東京", correct=False)), (3, dict(built=True)),
                          (3, dict(snapshot_ms=float("nan"))), (3, dict(producer=1))]:
            rows = self.rows.copy()
            rows[i] = rows[i] | change
            with self.subTest(i=i, change=change), self.assertRaises(ValueError):
                self.run_report(rows)

    def test_restart_order_and_missing_build_flag(self):
        reversed_phases = [r | {"started_ns": r["started_ns"] + 2*10**10}
                           if r["phase"] == "cold" and r["mode"] != "publish" else r
                           for r in self.rows]
        with self.assertRaises(ValueError):
            self.run_report(reversed_phases)
        self.rows[3].pop("built")
        with self.assertRaises(ValueError):
            self.run_report(self.rows)

    def test_parallel_readers_and_real_restarts(self):
        for change in (dict(instance="cold1"), dict(started_ns=10**18 + 10**11)):
            with self.assertRaises(ValueError):
                self.run_report([r | change if r["producer"] else r for r in self.rows])

    def test_consistently_forged_content_id(self):
        rows = [dict(r, snapshot_id="a"*64) if r["engine"] == "python" else r
                for r in self.rows]
        with self.assertRaises(ValueError):
            self.run_report(rows)

    def test_serial_producer_cannot_overlap_itself(self):
        for i in (1, 3):
            rows = self.rows.copy()
            rows[i] = dict(rows[i], started_ns=rows[i-1]["started_ns"] + 4_999_999)
            with self.subTest(i=i), self.assertRaises(ValueError):
                self.run_report(rows)

    def test_producers_must_overlap_in_flight(self):
        # The two producer lifetimes overlap, but the requests take turns.
        rows = [dict(r, started_ns=r["started_ns"] + r["producer"] * 5_000_000)
                for r in self.rows]
        with self.assertRaises(ValueError):
            self.run_report(rows)

    def test_drift_distinguishes_the_by_id_arm(self):
        self.rows[2].update(doc=1, answer="東京", correct=False)
        with self.assertRaisesRegex(ValueError, r"id=0 phase=cold engine=blood mode=id") as failure:
            self.run_report(self.rows)
        self.assertIn("expected=(0, 0, 5) actual=(1, 0, 2)", str(failure.exception))
        self.assertNotIn("東京", str(failure.exception))
