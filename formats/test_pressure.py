import unittest

from formats.pressure import MIB, burst, consume, fixture


class PressureTests(unittest.TestCase):
    def test_admission_and_bytes(self):
        for parser in ("python", "blood"):
            for sink, admitted in (("buffer", 2), ("stream", 8)):
                with self.subTest(parser=parser, sink=sink):
                    row = burst(parser, sink, 8, 8)
                    self.assertEqual(row["workers"], admitted)
                    self.assertEqual(row["bytes"], 16 * MIB)
                    self.assertGreaterEqual(row["completion_p95_ms"], row["service_p95_ms"])

    def test_corruption_and_truncation_are_rejected(self):
        chunks, expected = fixture(1)
        for parser in ("python", "blood"):
            for sink in ("buffer", "stream"):
                for bad in (chunks[:-1], [chunks[0], *reversed(chunks[1:-1]), chunks[-1]]):
                    with self.subTest(parser=parser, sink=sink):
                        with self.assertRaises(ValueError):
                            consume(parser, sink, bad, expected)
