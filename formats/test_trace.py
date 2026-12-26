"""Run after starting both framework Compose services."""
from collections import Counter
from pathlib import Path
import tempfile
import unittest

from formats.trace import trace


class TraceTests(unittest.TestCase):
    def test_actual_apps_and_storage_transitions(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for kib in (256, 2048):
                path = Path(folder) / str(kib) / "sample.bin"
                path.parent.mkdir()
                path.write_bytes(bytes(range(256)) * (4 * kib))
                paths.append(path)
            rows = list(trace(paths))

        self.assertEqual(Counter((r["parser"], r["kib"], r["threshold_mib"], r["round"]) for r in rows),
                         Counter((p, k, t, n) for p in ("python", "blood")
                                 for k, t in [(256,1), (2048,1), (2048,4)] for n in range(1, 11)))
        for row in rows:
            self.assertEqual(row["rolled"], row["size"] > row["threshold_mib"] * 1024**2)
            self.assertEqual(row["size"], row["kib"] * 1024)
            self.assertEqual(len(row["sha256"]), 64)
            self.assertGreater(row["parser_calls"], row["size"] // row["chunk_size"])
            self.assertGreater(row["spool_calls"], 1)
            times = [row[k + "_ms"] for k in ("parser", "spool", "endpoint", "other")]
            self.assertGreater(min(times), 0)
            self.assertAlmostEqual(sum(times), row["total_ms"])

    def test_saved_trace_matches_http(self):
        import json
        from formats.report import load
        from formats.stages import validate

        http = load(list(map(json.loads, Path("results/formats-http.jsonl").read_text().splitlines())))
        trace = list(map(json.loads, Path("results/formats-trace.jsonl").read_text().splitlines()))
        repeat = list(map(json.loads, Path("results/formats-repeat.jsonl").read_text().splitlines()))
        for run in (trace, repeat):
            self.assertEqual(len(validate(http, run)), 48)
        with self.assertRaises(ValueError):
            validate(http, [trace[1], trace[0]] + trace[2:])
        for key, value in [("parser_ms", float("inf")), ("sha256", "different"), ("rolled", not trace[0]["rolled"]),
                           ("round", 9), ("parser_ms", -1)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(http, [dict(trace[0], **{key: value})] + trace[1:])
