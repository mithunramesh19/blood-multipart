import unittest

from formats.burst import burst, MIB
from starlette.formparsers import MultiPartParser


class BurstTests(unittest.IsolatedAsyncioTestCase):
    async def test_same_bytes_different_storage(self):
        for size, threshold, rolled in [(MIB, 1, 0), (MIB + 1, 1, 2), (MIB + 1, 4, 0)]:
            row = await burst(size, threshold, 2)
            self.assertEqual(row["rolled"], rolled)
            self.assertEqual(row["bytes"], size * 2)
            self.assertGreater(row["elapsed_ms"], 0)
            self.assertEqual(MultiPartParser.spool_max_size, MIB)
