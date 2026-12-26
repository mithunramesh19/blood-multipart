"""Interrupt the final ASGI read after Gradio has staged real files."""
import asyncio
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from service.coalesce import middleware
from service.upload import DATA, HEADERS, PARSERS, SIZE, fixture, gr, httpx, route_utils
from gradio import routes
from starlette.requests import ClientDisconnect


class CleanupParser(route_utils.GradioMultiPartParser):
    async def parse(self):
        try:
            return await super().parse()
        except (ClientDisconnect, asyncio.CancelledError):
            # Gradio owns this list per request, including earlier completed parts.
            for file in self._files_to_close_on_error:
                file.close()
                Path(file.name).unlink(missing_ok=True)
            raise


async def request(app, parser, grouped, cleanup, event, root):
    endpoint = middleware(app) if grouped else app
    chunks, expected = fixture(DATA[:131329], 1 if event == "disconnect" else 2, 4096)
    final = chunks[-1][-5:]
    chunks[-1] = chunks[-1][:-5]

    async def stream():
        for chunk in chunks:
            yield chunk

    async def interrupt(scope, receive, send):
        async def read():
            message = await receive()
            if message["type"] == "http.request" and not message.get("more_body", False):
                if event == "disconnect":
                    return {"type": "http.disconnect"}
                if event == "cancel":
                    raise asyncio.CancelledError
                return dict(message, body=final)
            return message
        await endpoint(scope, read, send)

    transport = httpx.ASGITransport(app=interrupt)
    factory = CleanupParser if cleanup else route_utils.GradioMultiPartParser
    with (patch.object(routes, "GradioMultiPartParser", factory),
          patch.object(route_utils, "MultipartParser", PARSERS[parser])):
        async with httpx.AsyncClient(transport=transport, base_url="http://local") as client:
            try:
                response = await client.post("/gradio_api/upload", headers=HEADERS, content=stream())
            except (ClientDisconnect, asyncio.CancelledError) as exc:
                if type(exc) is not {"disconnect": ClientDisconnect, "cancel": asyncio.CancelledError}.get(event):
                    raise
                return type(exc).__name__
    if event != "complete" or response.status_code != 200:
        raise ValueError("Missing interruption or successful response")
    paths = [Path(path).resolve() for path in response.json()]
    if ([path.name for path in paths] != list(expected)
            or any(not p.is_relative_to(root) or p.read_bytes() != expected[p.name] for p in paths)):
        raise ValueError("Completed files changed")
    return "HTTP 200"


async def run():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        with patch.dict(os.environ, GRADIO_TEMP_DIR=str(root)), gr.Blocks(analytics_enabled=False) as app:
            pass
        app.max_file_size = SIZE
        for parser in PARSERS:
            for grouped in (False, True):
                for cleanup in (False, True):
                    for event in ("disconnect", "cancel", "complete"):
                        with tempfile.TemporaryDirectory(dir=root) as directory:
                            stage = Path(directory)
                            sentinel = stage / "unrelated.tmp"
                            sentinel.write_bytes(b"other upload")
                            app.app.uploaded_file_dir = directory
                            with patch.object(tempfile, "tempdir", directory):
                                status = await request(app.app, parser, grouped, cleanup, event, stage)
                            if sentinel.read_bytes() != b"other upload":
                                raise ValueError("Unrelated file changed")
                            sizes = sorted(p.stat().st_size for p in stage.rglob("*")
                                           if p.is_file() and p != sentinel)
                            yield dict(parser=parser, grouped=grouped, cleanup=cleanup, event=event,
                                       outcome=status, new_file_bytes=sizes)


async def main():
    async for row in run():
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
