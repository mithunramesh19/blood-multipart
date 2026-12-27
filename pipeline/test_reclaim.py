"""A tiny file and synthetic kernel counters, never the host cgroup."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pipeline.reclaim import probe, report


class ReclaimTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.group = self.root / 'group'
        self.group.mkdir()
        (self.group / 'memory.max').write_text('335544320')
        (self.group / 'memory.current').write_text('335540000')
        self.counters(1)

    def counters(self, n):
        (self.group / 'memory.events').write_text(f'max {n}\noom 0\noom_kill 0\n')
        (self.group / 'memory.stat').write_text(f'pgscan {n*5}\npgsteal {n*3}\n')
        (self.group / 'memory.pressure').write_text(
            f'some avg10=0.00 total={n*2}\nfull avg10=0.00 total={n}\n')

    def run_probe(self):
        def finish(seconds):
            self.assertTrue((self.root / 'ready').exists())
            self.counters(4)
            (self.root / 'stop').touch()

        return probe(self.root, self.group, 'id-cold', 'shelf-0', blocks=1, sleep=finish)

    def test_sample_after_prefill_and_stop(self):
        result = self.run_probe()
        self.assertEqual(result['reads'], 1)
        self.assertEqual(result['events_max'], 3)
        self.assertEqual(result['pgscan'], 15)
        self.assertEqual(result['pgsteal'], 9)
        self.assertEqual(result['some_us'], 6)
        self.assertEqual(result['full_us'], 3)
        self.assertIsNone(result['peak_bytes'])
        self.assertFalse((self.root / 'ready').exists())

    def test_wrong_limit_never_ready(self):
        for value in ('max', '402653184'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                (self.group / 'memory.max').write_text(value)
                self.run_probe()

    def test_report_requires_every_worker_under_pressure(self):
        (self.group / 'memory.pressure').unlink()
        (self.group / 'memory.peak').write_text('335544320')
        sample = self.run_probe()
        self.assertIsNone(sample['some_us'])
        rows = [dict(sample, worker=w, job=j) for w in ('shelf-0', 'shelf-1')
                for j in ('id-cold', 'id-restarted')]
        report(rows)
        for incomplete in (rows[:-1], rows + rows[:1]):
            with self.assertRaises(ValueError):
                report(incomplete)
        for key, value in [('events_max', 0), ('pgscan', 0), ('pgsteal', 0),
                           ('oom', 1), ('oom_kill', 1), ('oom', None),
                           ('max_bytes', 0), ('full_us', -1), ('oom_kill', False),
                           ('peak_bytes', sample['current_bytes'] - 1),
                           ('stopped_ns', sample['started_ns'])]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                report([dict(rows[0], **{key: value}), *rows[1:]])
        late = dict(rows[0], started_ns=sample['stopped_ns'], stopped_ns=sample['stopped_ns']+1)
        with self.assertRaises(ValueError):
            report([late, *rows[1:]])

    def test_queries_must_run_inside_matching_probes(self):
        from pipeline.reclaim import check_windows

        probe = dict(job="id-cold", worker="shelf-0", started_ns=1, stopped_ns=5000)
        row = dict(phase="cold", producer=0, worker="shelf-0", started_ns=10, total_ms=.003)
        check_windows([probe], [row])
        with self.assertRaises(ValueError):
            check_windows([probe], iter(()))
        with self.assertRaises(ValueError):
            check_windows([probe, dict(probe, worker="shelf-1")], [row])
        for change in (dict(phase="restarted"), dict(worker="shelf-1"), dict(producer=1),
                       dict(started_ns=0), dict(total_ms=.006)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_windows([probe], [row | change])

    def test_partial_prefill_cannot_announce_readiness(self):
        import os
        from unittest.mock import patch

        # Fail on the second writeback. A single final sync would miss the
        # budget and an incomplete file must not admit the publisher.
        sizes = []
        sync = os.fsync

        def disk(fd):
            self.assertFalse((self.root / "ready").exists())
            sizes.append(os.fstat(fd).st_size)
            if len(sizes) == 2:
                raise OSError("writeback failed")
            sync(fd)

        def stop(_):
            (self.root / 'stop').touch()

        with patch('os.fsync', disk), self.assertRaisesRegex(OSError, "writeback failed"):
            probe(self.root, self.group, 'id-cold', 'shelf-0', blocks=9, sleep=stop)
        self.assertEqual(sizes, [8 << 20, 9 << 20])
        self.assertFalse((self.root / 'ready').exists())
        self.assertEqual(list(self.root.iterdir()), [self.group])
