import unittest

from service.upload import fixture, run


class GradioTests(unittest.IsolatedAsyncioTestCase):
    def test_uneven_files(self):
        _, expected = fixture(b"12345", 2, 2)
        self.assertEqual(list(expected.values()), [b"12", b"345"])

    async def test_verified_uploads_and_rejection(self):
        rows = [row async for row in run(1)]
        self.assertEqual(len(rows), 12)
        for name in ("python", "blood"):
            arm = [row for row in rows if row["parser"] == name]
            self.assertEqual({(r["files"], r["payload"], r["read_kib"]) for r in arm},
                             {(n, size, k) for n, size in [(1, 2**18), (1, 2**21), (32, 2**21)]
                              for k in (4, 64)})
            self.assertTrue(all(row["elapsed_ms"] > 0 for row in arm))
