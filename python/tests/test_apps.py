"""Real applications: the FastAPI example, and frameworks that use python-multipart."""

import hashlib
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import FastAPI, UploadFile
import httpx
from starlette import formparsers

from blood_multipart import MultipartParser

sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))
import fastapi_large_files  # noqa: E402
import fastapi_stream  # noqa: E402

PAYLOAD = bytes(range(256)) * 5000 + b"\r\n--"
EMPTY_FIELD = (b'--b\r\nContent-Disposition: form-data; name="note"\r\n\r\n'
               b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n\r\nhi')
RAW = {"content-type": "multipart/form-data; boundary=b"}


def client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


class FastAPIExample(unittest.IsolatedAsyncioTestCase):
    async def test_hashes_files_and_reads_fields(self):
        async with client(fastapi_stream.app) as http:
            reply = await http.post("/upload", data={"note": "h\u00e9"}, files={"file": ("a.bin", PAYLOAD)})
        self.assertEqual(reply.json(), {"fields": {"note": "h\u00e9"}, "files": [
            {"name": "a.bin", "size": len(PAYLOAD), "sha256": hashlib.sha256(PAYLOAD).hexdigest()}]})

    async def test_an_empty_field_keeps_the_file_after_it(self):
        async with client(fastapi_stream.app) as http:
            reply = await http.post("/upload", content=EMPTY_FIELD + b"\r\n--b--", headers=RAW)
        self.assertEqual(reply.json()["fields"], {"note": ""})
        self.assertEqual(reply.json()["files"][0]["size"], 2)

    async def test_bad_uploads_get_a_400(self):
        async with client(fastapi_stream.app) as http:
            for body, headers in ((EMPTY_FIELD, RAW), (b"x", RAW), (b"{}", {"content-type": "text/json"})):
                reply = await http.post("/upload", content=body, headers=headers)
                self.assertEqual(reply.status_code, 400, reply.text)


    async def test_large_files_example(self):
        sent = {"big.bin": PAYLOAD, "small.txt": b"hi", "empty": b""}
        async with client(fastapi_large_files.app) as http:
            reply = await http.post("/upload", files=[("f", item) for item in sent.items()])
            self.assertEqual(reply.json(), [
                {"name": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                for name, data in sent.items()])
            cut_off = await http.post("/upload", content=EMPTY_FIELD, headers=RAW)
            self.assertEqual(cut_off.status_code, 400)


class Compatibility(unittest.IsolatedAsyncioTestCase):
    """The callback class runs inside frameworks written for python-multipart.

    Neither framework offers a setting for this, so the tests replace a private
    name. That shows the class is compatible. It is not a way to install it.
    """

    async def test_starlette_forms(self):
        app = FastAPI()

        @app.post("/")
        async def upload(file: UploadFile):
            return {"sha256": hashlib.sha256(await file.read()).hexdigest()}

        swapped = SimpleNamespace(MultipartParser=MultipartParser,
                                  QuerystringParser=formparsers.multipart.QuerystringParser)
        with patch.object(formparsers, "multipart", swapped):
            async with client(app) as http:
                reply = await http.post("/", files={"file": ("a.bin", PAYLOAD)})
                self.assertEqual(reply.json()["sha256"], hashlib.sha256(PAYLOAD).hexdigest())
                cut_off = await http.post("/", content=EMPTY_FIELD, headers=RAW)
                self.assertEqual(cut_off.status_code, 400)

    @unittest.skipUnless(importlib.util.find_spec("gradio"), "gradio is not installed")
    async def test_gradio_uploads(self):
        os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, GRADIO_TEMP_DIR=folder):
            import gradio
            from gradio import route_utils

            with gradio.Blocks(analytics_enabled=False) as blocks:
                pass
            blocks.max_file_size = None  # launch() would set this
            with patch.object(route_utils, "MultipartParser", wraps=MultipartParser) as used:
                async with client(gradio.routes.App.create_app(blocks)) as http:
                    reply = await http.post("/gradio_api/upload", files={"files": ("a.bin", PAYLOAD)})
            self.assertEqual(reply.status_code, 200, reply.text)
            used.assert_called_once()
            self.assertEqual(Path(reply.json()[0]).read_bytes(), PAYLOAD)


if __name__ == "__main__":
    unittest.main()
