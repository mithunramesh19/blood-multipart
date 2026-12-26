"""Use a fresh interpreter per parser and spool threshold, as in the benchmark."""
import hashlib
import os
import unittest

import httpx

from batches.app import app
from framework.test_app import tracked_spools


class BatchTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def test_equal_bytes_preserve_order_and_per_file_storage(self):
        # Distinct segments catch reordering even when every file has the same size.
        data = b"".join(bytes([n]) * (256 * 1024) for n in range(8))
        limit = int(os.getenv("SPOOL_MIB", "1")) * 1024**2
        for count in (1, 2, 8):
            with self.subTest(count=count):
                size = len(data) // count
                parts = [(f"{i}.bin", data[i * size:(i + 1) * size]) for i in range(count)]
                with tracked_spools() as spools:
                    response = await self.client.post(
                        "/batch", files=[("files", part) for part in parts], data={"caption": "Q4"}
                    )
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json(), {
                    "caption": "Q4", "parser": os.getenv("PARSER", "python"),
                    "files": [{"filename": name, "size": size, "sha256": hashlib.sha256(body).hexdigest(),
                               "rolled": size > limit} for name, body in parts],
                })
                self.assertEqual([f._rolled for f in spools], [size > limit] * count)
                self.assertTrue(all(f.closed for f in spools))

    async def test_validation_error_closes_every_file(self):
        with tracked_spools() as spools:
            response = await self.client.post(
                "/batch", files=[("files", ("big.bin", bytes(2 * 1024**2))), ("files", ("empty", b""))]
            )
        self.assertEqual(response.status_code, 422)  # missing caption
        self.assertEqual(len(spools), 2)
        self.assertTrue(all(f.closed for f in spools))
