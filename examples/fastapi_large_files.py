"""Hash very large files in a second thread while the next bytes arrive.

    MALLOC_TRIM_THRESHOLD_=16777216 MALLOC_MMAP_THRESHOLD_=16777216 \\
        uvicorn fastapi_large_files:app --app-dir examples

Receiving and hashing take most of the time on a large file. fastapi_stream.py does them
in turn. Here they overlap, which uses more than one CPU core. At most one chunk waits, so
memory stays flat. For small files the hand-over costs more than it saves, so they are
hashed directly.

The two settings tell Linux's memory allocator to reuse the space of each network
read. Otherwise it returns the space and asks for it again every time.
"""

import asyncio
import hashlib

from fastapi import FastAPI, HTTPException, Request

from blood_multipart import MultipartError, read_parts

app = FastAPI()

WORTH_A_THREAD = 64 * 1024


async def hash_part(part):
    digest, size, hashing = hashlib.sha256(), 0, None
    try:
        async for chunk in part:
            size += len(chunk)
            if hashing:
                await hashing
                hashing = None
            if len(chunk) < WORTH_A_THREAD:
                digest.update(chunk)
            else:
                hashing = asyncio.create_task(asyncio.to_thread(digest.update, chunk))
    finally:
        # Also when the client disconnects: a thread cannot be stopped halfway.
        if hashing:
            await hashing
    return {"name": part.filename, "size": size, "sha256": digest.hexdigest()}


@app.post("/upload")
async def upload(request: Request):
    # A real application also limits the number and size of files, as fastapi_stream.py does.
    try:
        return [await hash_part(part) async for part in
                read_parts(request.headers.get("content-type", ""), request.stream())]
    except MultipartError as error:
        raise HTTPException(400, str(error)) from error
