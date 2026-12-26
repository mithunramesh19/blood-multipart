import unittest
from email.parser import BytesParser
from hashlib import sha256

from framework.protocol import CLIENTS, SIZES, fixture, metrics, verify


class Protocol(unittest.TestCase):
    def test_independent_decode(self):
        self.assertEqual(CLIENTS, (1, 10, 50, 100))
        self.assertLess(min(SIZES), 1024**2)
        self.assertGreater(max(SIZES), 1024**2)
        for size in SIZES:
            mime, body, expected = fixture(size)
            message = BytesParser().parsebytes(f"Content-Type: {mime}\r\n\r\n".encode() + body)
            caption, file = message.get_payload()
            data = file.get_payload(decode=True)
            self.assertEqual(len(data), size)
            self.assertEqual(expected, dict(filename=file.get_filename(), size=size,
                                            caption=caption.get_payload(), sha256=sha256(data).hexdigest()))

    def test_reject_wrong_worker_or_corruption(self):
        expected = fixture(1024)[2]
        actual = dict(expected, parser="blood")
        verify(actual, expected, "blood")
        for key in actual:
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify({**actual, key: "wrong"}, expected, "blood")

    def test_wall_time_and_nearest_rank(self):
        self.assertEqual(metrics(1024**2, 2, list(range(100, 0, -1))),
                         dict(mib_s=50, p50_ms=50, p95_ms=95, p99_ms=99))
