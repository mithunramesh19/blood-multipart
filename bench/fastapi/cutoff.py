"""Cut one upload short at every possible byte and see what FastAPI answers.

    PARSER=python python bench/fastapi/cutoff.py
    PARSER=blood  python bench/fastapi/cutoff.py

The request is otherwise valid: its length header matches the shortened body, as
when a client or proxy truncates a file before sending. If the connection itself
drops, the server notices with either parser. How the route asks for its files
matters, so three common ways are tried. With python-multipart an app can also
make this check itself, as events() in app.py does.
"""
import asyncio
import hashlib
import json
from collections import Counter

import httpx
from fastapi import UploadFile

from app import PARSER, app
from run import BOUNDARY, binary, multipart


async def listing(files):
    return [[len(data := await file.read()), hashlib.sha256(data).hexdigest()] for file in files]


@app.post("/cut/list")
async def as_list(files: list[UploadFile]):
    return await listing(files)


@app.post("/cut/named")
async def as_named(photo0: UploadFile, photo1: UploadFile, photo2: UploadFile):
    return await listing([photo0, photo1, photo2])


ROUTES = {
    "request.form()": "/form/hash",
    "files: list[UploadFile]": "/cut/list",
    "three required files": "/cut/named",
}


async def main():
    results = {name: await sweep(path) for name, path in ROUTES.items()}
    print(json.dumps({"parser": PARSER, "routes": results}, indent=2))


async def sweep(path):
    body, expected = multipart([(f"photo-{i}.jpg", binary(200, i)) for i in range(3)])
    if path == "/cut/named":
        for i in range(3):
            body = body.replace(b'name="files"', b'name="photo%d"' % i, 1)
    seen, example = Counter(), {}
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for cut in range(len(body) + 1):
            reply = await client.post(path, content=body[:cut], headers={
                "Content-Type": "multipart/form-data; boundary=" + BOUNDARY.decode()})
            if reply.status_code != 200:
                outcome = f"{reply.status_code} rejected"
            else:
                parts = reply.json()
                missing = len(expected) - len(parts)
                damaged = parts != expected[:len(parts)]
                outcome = "200 complete" if parts == expected else (
                    f"200 with {missing} of 3 files missing" + (", one damaged" if damaged else ""))
            seen[outcome] += 1
            example.setdefault(outcome, cut)
    return {"cuts": len(body) + 1, "outcomes": dict(sorted(seen.items())), "first_cut_at": example}


asyncio.run(main())
