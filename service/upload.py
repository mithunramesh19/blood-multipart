"""Exercise Gradio's own upload endpoint locally. Run in a dedicated process."""
import asyncio
import json
import os
from pathlib import Path
import tempfile
from time import perf_counter_ns
from unittest.mock import patch

os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
os.environ["HF_HUB_OFFLINE"] = "1"

import gradio as gr
from gradio import route_utils
import httpx

from formats.pressure import BLOCKS, SIZE
from native import MultipartParser

PARSERS = {"python": route_utils.MultipartParser, "blood": MultipartParser}
HEADERS = {"Content-Type": "multipart/form-data; boundary=bench"}
DATA = b"".join(BLOCKS)


def fixture(data, files, read):
    width = len(data) // files
    return multipart([data[i * width:(i + 1) * width] if i + 1 < files else data[i * width:]
                      for i in range(files)], read)


def multipart(payloads, read):
    parts = []
    expected = {}
    for i, payload in enumerate(payloads):
        name = f"input-{i}.bin"
        expected[name] = payload
        parts.append(f'--bench\r\nContent-Disposition: form-data; name="files"; '
                     f'filename="{name}"\r\n\r\n'.encode() + payload + b"\r\n")
    body = b"".join(parts) + b"--bench--\r\n"
    return [body[i:i + read] for i in range(0, len(body), read)], expected


async def upload(client, root, parser, chunks, expected, reject=False, *, received=None):
    async def stream():
        for chunk in chunks:
            yield chunk

    created = 0

    def construct(boundary, callbacks):
        nonlocal created
        created += 1
        return PARSERS[parser](boundary, callbacks)

    with patch.object(route_utils, "MultipartParser", construct):
        start = perf_counter_ns()
        response = await client.post("/gradio_api/upload", headers=HEADERS, content=stream())
        elapsed = (perf_counter_ns() - start) / 1e6
    if created != 1:
        raise ValueError("Upload bypassed the selected multipart parser")
    if reject:
        if response.status_code != 413 or "maximum allowed size" not in response.text:
            raise ValueError("Gradio did not enforce its file size limit")
    else:
        response.raise_for_status()
        paths = [Path(path).resolve() for path in response.json()]
        if [path.name for path in paths] != list(expected):
            raise ValueError("Wrong file count, name or order")
        for path in paths:
            if not path.is_relative_to(root):
                raise ValueError("Unexpected upload path")
            payload = path.read_bytes()
            if payload != expected[path.name]:
                raise ValueError("Incorrect upload path or bytes")
            if received is not None:
                received.append(payload)
            path.unlink()
    if any(p.is_file() for p in root.rglob("*")):
        raise ValueError("Unexpected output or leftover temporary file")
    return elapsed


async def run(rounds):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        with patch.dict(os.environ, GRADIO_TEMP_DIR=str(root)), gr.Blocks(analytics_enabled=False) as app:
            pass
        app.max_file_size = SIZE
        transport = httpx.ASGITransport(app=app.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://local") as client:
            with patch.object(tempfile, "tempdir", str(root)):
                for parser in PARSERS:
                    await upload(client, root, parser, *fixture(DATA + b"x", 1, 65536), reject=True)
                for data, files in ((DATA[:2**18], 1), (DATA, 1), (DATA, 32)):
                    for kib in (4, 64):
                        chunks, expected = fixture(data, files, kib * 1024)
                        for parser in PARSERS:
                            await upload(client, root, parser, chunks, expected)
                        for trial in range(rounds):
                            for name in reversed(PARSERS) if trial % 2 else PARSERS:
                                ms = await upload(client, root, name, chunks, expected)
                                yield dict(parser=name, trial=trial, files=files, payload=len(data),
                                           read_kib=kib, elapsed_ms=ms)


async def main():
    async for row in run(12):
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
