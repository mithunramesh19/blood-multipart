import unittest

from service.replay import cut, replay


class TraceTests(unittest.TestCase):
    def test_truncated_and_empty_reads(self):
        for bad in ([1], [3], [1, 0, 1], [-1, 3]):
            with self.assertRaises(ValueError):
                cut(b'ab', bad)
        self.assertEqual(cut(b'ab', [1, 1]), [b'a', b'b'])

    def test_both_parsers_get_both_schedules(self):
        rows = list(replay(smoke=True))
        self.assertEqual(len(rows), 16)
        for row in rows:
            self.assertEqual(set(row['cpu_ms']), {'python', 'blood'})
            self.assertGreater(row['writes'], 1)
