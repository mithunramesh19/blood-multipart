"""Compare direct and grouped delivery of the same 4 KiB Gradio upload reads."""
import asyncio
from contextlib import AsyncExitStack
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from service.upload import DATA, PARSERS, SIZE, fixture, gr, httpx, upload


def grouped(receive, limit=65536):
    pending = None

    async def read():
        nonlocal pending
        data = bytearray()
        while True:
            message = pending if pending is not None else await receive()
            pending = None
            if message["type"] != "http.request":
                return message  # A disconnect invalidates any pending bytes.
            piece = message.get("body", b"")
            more = message.get("more_body", False)
            if not data and (len(piece) >= limit or not more):
                return message
            if len(data) + len(piece) > limit:
                pending = message
                return {"type": "http.request", "body": bytes(data), "more_body": True}
            data.extend(piece)
            if len(data) == limit or not more:
                return {"type": "http.request", "body": bytes(data), "more_body": more}

    return read


def middleware(app):
    async def wrapped(scope, receive, send):
        if scope["type"] == "http" and scope["path"] == "/gradio_api/upload":
            receive = grouped(receive)
        await app(scope, receive, send)

    return wrapped


async def run(rounds):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        with patch.dict(os.environ, GRADIO_TEMP_DIR=str(root)), gr.Blocks(analytics_enabled=False) as app:
            pass
        app.max_file_size = SIZE
        async with AsyncExitStack() as stack:
            stack.enter_context(patch.object(tempfile, "tempdir", str(root)))
            clients = []
            for endpoint in (app.app, middleware(app.app)):
                transport = httpx.ASGITransport(app=endpoint)
                client = httpx.AsyncClient(transport=transport, base_url="http://local")
                clients.append(await stack.enter_async_context(client))
                for parser in PARSERS:
                    await upload(client, root, parser, *fixture(DATA + b"x", 1, 4096), reject=True)

            for data, files in ((DATA[:2**18], 1), (DATA, 1), (DATA, 32)):
                chunks, expected = fixture(data, files, 4096)
                for trial in range(-1, rounds):
                    for parser in reversed(PARSERS) if trial % 2 else PARSERS:
                        for enabled in (False, True) if (trial // 2) % 2 else (True, False):
                            ms = await upload(clients[enabled], root, parser, chunks, expected)
                            if trial >= 0:
                                yield dict(parser=parser, trial=trial, files=files, payload=len(data),
                                           read_kib=4, grouped=enabled, elapsed_ms=ms)


async def main():
    async for row in run(12):
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
