"""Run in a fresh process per parser so no patch can leak across comparisons."""
import asyncio
import hashlib
from contextlib import contextmanager
import os
import unittest
from unittest.mock import patch

import httpx
import python_multipart
from starlette import formparsers

from framework.app import app
from framework.protocol import fixture


@contextmanager
def tracked_spools():
    """Observe the actual Starlette files, including closure after failures."""
    files = []
    original = formparsers.SpooledTemporaryFile

    def track(**kwargs):
        files.append(original(**kwargs))
        return files[-1]

    with patch.object(formparsers, "SpooledTemporaryFile", track):
        yield files


class UploadTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)
        self.parser = os.getenv("PARSER", "python")

    async def test_selected_parser_actually_handles_request(self):
        health = await self.client.get("/health")
        self.assertEqual(health.json(), {"parser": self.parser, "pid": os.getpid()})
        expected = python_multipart.MultipartParser
        if self.parser == "blood":
            from native import MultipartParser as expected
        self.assertIs(formparsers.multipart.MultipartParser, expected)
        with patch.object(formparsers.multipart, "MultipartParser", wraps=expected) as constructor:
            await self.check_upload(b"")
            constructor.assert_called_once()

    async def check_upload(self, payload):
        response = await self.client.post(
            "/upload", files={"file": ("café.bin", payload)}, data={"caption": "東京"}
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {
            "sha256": hashlib.sha256(payload).hexdigest(),
            "size": len(payload),
            "filename": "café.bin",
            "caption": "東京",
            "parser": self.parser,
        })

    async def test_spooling_and_cleanup(self):
        limit = formparsers.MultiPartParser.spool_max_size
        self.assertEqual(limit, 1024**2)
        for size in [limit - 1, limit, limit + 1]:
            with self.subTest(size=size):
                with tracked_spools() as files:
                    await self.check_upload(b"\xff" * size)
                self.assertEqual(len(files), 1)
                self.assertEqual(files[0]._rolled, size > limit)
                self.assertTrue(files[0].closed)

    async def test_cancellation_closes_spilled_file(self):
        content_type, body, _ = fixture(2 * 1024**2)

        async def interrupted():
            yield body.removesuffix(b"\r\n--bench-v1--\r\n")
            raise asyncio.CancelledError

        with tracked_spools() as files, self.assertRaises(asyncio.CancelledError):
            await self.client.post(
                "/upload", content=interrupted(), headers={"Content-Type": content_type}
            )
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0]._rolled)
        self.assertTrue(files[0].closed)

    async def test_boundary_split_at_every_byte(self):
        data = b"\xff\x00\r\n--edgeX!"
        body = (
            b'--edge\r\nContent-Disposition: form-data; name="caption"\r\n\r\nintro\r\n'
            b'--edge\r\nContent-Disposition: form-data; name="file"; filename="x"\r\n\r\n'
            + data + b"\r\n--edge--\r\n"
        )

        async def chunks():
            for byte in body:
                yield bytes([byte])

        response = await self.client.post(
            "/upload", content=chunks(), headers={"Content-Type": "multipart/form-data; boundary=edge"}
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(response.json()["caption"], "intro")

    async def test_oversized_text_field_rejected(self):
        response = await self.client.post(
            "/upload", files={"file": ("a", b"b")}, data={"caption": "x" * (1024**2 + 1)}
        )
        self.assertEqual(response.status_code, 400)

    async def test_missing_required_caption(self):
        response = await self.client.post("/upload", files={"file": ("a", b"b")})
        self.assertEqual(response.status_code, 422)

    async def test_unfinished_trailing_part_documents_a_known_difference(self):
        # Both required fields have ended, but the request promises another
        # part. python-multipart 0.0.37 returns those fields at EOF. Blood
        # requires an explicit closing delimiter. Keep this out of timings.
        content_type, body, _ = fixture(8)
        incomplete = body.removesuffix(b"--\r\n") + b"\r\n"
        response = await self.client.post(
            "/upload", content=incomplete, headers={"Content-Type": content_type}
        )
        self.assertEqual(response.status_code, 400 if self.parser == "blood" else 200)

    async def test_invalid_header(self):
        response = await self.client.post(
            "/upload", content=b"--edge\r\nBad Header\r\n\r\nabc\r\n--edge--\r\n",
            headers={"Content-Type": "multipart/form-data; boundary=edge"},
        )
        self.assertEqual(response.status_code, 400)
