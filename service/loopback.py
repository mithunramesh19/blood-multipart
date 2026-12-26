"""Observe application reads through a real HTTP/1.1 loopback connection."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import socket
import tempfile
from unittest.mock import patch

import uvicorn
from service.upload import DATA, SIZE, PARSERS, gr, httpx, fixture, upload


async def run(root, rounds):
    with patch.dict(os.environ, GRADIO_TEMP_DIR=str(root)), gr.Blocks(analytics_enabled=False) as app:
        pass
    app.max_file_size = SIZE
    reads = []

    async def observe(scope, receive, send):
        async def read():
            event = await receive()
            if event.get('body'):
                reads.append(len(event['body']))
            return event
        await app.app(scope, read, send)

    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(observe, host='127.0.0.1', port=port, http='h11',
                                              lifespan='off', ws='none', log_level='error'))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    if task.done():
                        raise RuntimeError('server stopped')
                    await asyncio.sleep(.01)
            async with httpx.AsyncClient(base_url=f'http://127.0.0.1:{port}', trust_env=False) as client:
                for count in (1,32):
                    for width in (4,64):
                        chunks, expected = fixture(DATA, count, width * 1024)
                        for t in range(-1, rounds):
                            for parser in reversed(PARSERS) if t%2 else PARSERS:
                                reads.clear()
                                ms = await upload(client, root, parser, chunks, expected)
                                if sum(reads) != sum(map(len,chunks)):
                                    raise RuntimeError('wire byte count changed')
                                if t >= 0:
                                    print(json.dumps(dict(files=count, sender_kib=width, trial=t,
                                                          parser=parser, ms=ms, reads=reads)), flush=True)
        finally:
            server.should_exit = True
            await task


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as name, patch.object(tempfile,'tempdir',name):
        asyncio.run(run(Path(name).resolve(), 1 if args.smoke else 12))
