"""One FastAPI app, one parser per process. Everything but the parser is shared.

PARSER=python       python-multipart, the parser FastAPI uses today
PARSER=blood        blood_multipart.MultipartParser, behind the same callbacks
PARSER=blood-parts  blood_multipart.read_parts, the simpler interface (/stream routes only)
PARSER=none         no parsing: the most any parser could ever save
"""
import asyncio
import hashlib
import os
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace

from fastapi import FastAPI, HTTPException, Request
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import MultipartParser, parse_options_header
from starlette import formparsers

PARSER = os.environ.get("PARSER", "python")
STORAGE = os.environ.get("STORAGE")  # S3 endpoint, for the /store routes
BUCKET = "uploads"
PART = 8 * 1024 * 1024  # S3 refuses multipart pieces under 5 MiB

if PARSER.startswith("blood"):
    from blood_multipart import MultipartError, MultipartParser, read_parts

    # Starlette has no setting for its parser, so replace its module reference.
    # Good enough to compare the same form route. Not a way to ship it.
    formparsers.multipart = SimpleNamespace(
        MultipartParser=MultipartParser,
        QuerystringParser=formparsers.multipart.QuerystringParser,
    )
elif PARSER not in ("python", "none"):
    raise ValueError("PARSER must be python, blood, blood-parts or none")

app = FastAPI()


@app.get("/stats")
async def stats(reset: bool = False):
    """CPU seconds and peak memory of this server process."""
    if reset:
        with open("/proc/self/clear_refs", "w") as file:
            file.write("5")
    with open("/proc/self/status") as file:
        peak = next(int(line.split()[1]) for line in file if line.startswith("VmHWM"))
    return {"parser": PARSER, "cpu": time.process_time(), "peak_kib": peak}


async def events(request):
    """Yield a list of (kind, value) for each network read, while the body arrives.

    Kinds: "part" with a header dict, "data" with bytes, "end" with None.
    The list is reused, so finish with it before asking for the next one.
    Raises on a malformed body and on one that stops before its last boundary.
    """
    _, options = parse_options_header(request.headers.get("content-type"))
    boundary = options.get(b"boundary")
    if not boundary:
        raise HTTPException(400, "Missing boundary")
    out, headers, field, value = [], {}, [], []
    done = False

    def begin():
        headers.clear()

    def on_field(data, start, end):
        field.append(data[start:end])

    def on_value(data, start, end):
        value.append(data[start:end])

    def header_end():
        headers[b"".join(field).lower()] = b"".join(value)
        field.clear()
        value.clear()

    def finish():
        nonlocal done
        done = True

    parser = MultipartParser(boundary, {
        "on_part_begin": begin,
        "on_header_field": on_field,
        "on_header_value": on_value,
        "on_header_end": header_end,
        "on_headers_finished": lambda: out.append(("part", dict(headers))),
        "on_part_data": lambda data, start, end: out.append(("data", data[start:end])),
        "on_part_end": lambda: out.append(("end", None)),
        "on_end": finish,
    })
    try:
        async for chunk in request.stream():
            if chunk:
                parser.write(chunk)
                yield out
                out.clear()
        parser.finalize()
    except MultipartParseError as error:
        raise HTTPException(400, str(error)) from error
    if not done:
        raise HTTPException(400, "Upload ended before its closing boundary")


async def raw(request):
    """The whole body as one part. Only for measuring the cost of everything else."""
    yield [("part", {})]
    async for chunk in request.stream():
        if chunk:
            yield [("data", chunk)]
    yield [("end", None)]


async def parts(request):
    """The same events, taken from read_parts."""
    try:
        async for part in read_parts(request.headers.get("content-type", ""), request.stream()):
            yield [("part", part.headers)]
            async for chunk in part:
                yield [("data", chunk)]
            yield [("end", None)]
    except MultipartError as error:
        raise HTTPException(400, str(error)) from error


source = {"none": raw, "blood-parts": parts}.get(PARSER, events)


async def hash_parts(request):
    parts = []
    try:
        async for part in read_parts(request.headers.get("content-type", ""), request.stream()):
            digest, size = hashlib.sha256(), 0
            async for chunk in part:
                digest.update(chunk)
                size += len(chunk)
            parts.append([size, digest.hexdigest()])
    except MultipartError as error:
        raise HTTPException(400, str(error)) from error
    return parts


@app.post("/stream/hash")
async def stream_hash(request: Request):
    """Hash every part as it arrives. No temporary file."""
    if PARSER == "blood-parts":
        return await hash_parts(request)
    parts, digest, size = [], None, 0
    async for batch in source(request):
        for kind, value in batch:
            if kind == "data":
                digest.update(value)
                size += len(value)
            elif kind == "part":
                digest, size = hashlib.sha256(), 0
            else:
                parts.append([size, digest.hexdigest()])
    return parts


@app.post("/form/hash")
async def form_hash(request: Request):
    """The usual route: Starlette saves the form, then the app reads it back."""
    parts = []
    async with request.form(max_files=5000) as form:
        for _, file in form.multi_items():
            digest, size = hashlib.sha256(), 0
            while chunk := await file.read(64 * 1024):
                digest.update(chunk)
                size += len(chunk)
            parts.append([size, digest.hexdigest()])
    return parts


class Upload:
    """Send one file to S3 in pieces, with one piece in flight at a time."""

    def __init__(self, client, key):
        self.client, self.key = client, key
        self.buffer, self.size, self.id = bytearray(), 0, None
        self.etags, self.sending = [], None

    async def write(self, data):
        self.buffer += data
        self.size += len(data)
        if len(self.buffer) >= PART:
            await self._flush()

    async def _flush(self):
        await self._settle()
        if self.id is None:
            made = await self.client.create_multipart_upload(Bucket=BUCKET, Key=self.key)
            self.id = made["UploadId"]
        body, self.buffer = bytes(self.buffer), bytearray()
        self.sending = asyncio.create_task(self.client.upload_part(
            Bucket=BUCKET, Key=self.key, UploadId=self.id,
            PartNumber=len(self.etags) + 1, Body=body))

    async def _settle(self):
        if self.sending:
            task, self.sending = self.sending, None
            self.etags.append((await task)["ETag"])

    async def close(self):
        if self.id is None:
            await self.client.put_object(Bucket=BUCKET, Key=self.key, Body=bytes(self.buffer))
            return
        if self.buffer:
            await self._flush()
        await self._settle()
        parts = [{"ETag": tag, "PartNumber": n} for n, tag in enumerate(self.etags, 1)]
        await self.client.complete_multipart_upload(
            Bucket=BUCKET, Key=self.key, UploadId=self.id, MultipartUpload={"Parts": parts})

    async def abort(self):
        """A rejected upload must leave nothing behind in storage."""
        if self.sending:
            self.sending.cancel()
            await asyncio.gather(self.sending, return_exceptions=True)
        if self.id:
            await self.client.abort_multipart_upload(Bucket=BUCKET, Key=self.key, UploadId=self.id)


if STORAGE:
    from aiobotocore.config import AioConfig
    from aiobotocore.session import get_session

    @asynccontextmanager
    async def lifespan(app):
        async with get_session().create_client(
            "s3", endpoint_url=STORAGE, region_name="us-east-1",
            aws_access_key_id="bench", aws_secret_access_key="benchbench",
            config=AioConfig(s3={"addressing_style": "path"}, max_pool_connections=64),
        ) as client:
            app.state.s3 = client
            yield

    app.router.lifespan_context = lifespan


@app.post("/stream/store")
async def stream_store(request: Request, key: str):
    """Hash each file and forward it to S3 while the upload is still arriving."""
    parts, upload, digest = [], None, None
    try:
        async for batch in source(request):
            for kind, value in batch:
                if kind == "data":
                    digest.update(value)
                    await upload.write(value)
                elif kind == "part":
                    digest = hashlib.sha256()
                    upload = Upload(app.state.s3, f"{key}-{len(parts)}")
                else:
                    await upload.close()
                    parts.append([upload.size, digest.hexdigest()])
                    upload = None
    except BaseException:
        if upload:
            await upload.abort()
        raise
    return parts


@app.post("/form/store")
async def form_store(request: Request, key: str):
    """The usual route to S3: save the whole form first, then send it."""
    parts = []
    async with request.form(max_files=5000) as form:
        for _, file in form.multi_items():
            digest, upload = hashlib.sha256(), Upload(app.state.s3, f"{key}-{len(parts)}")
            while chunk := await file.read(64 * 1024):
                digest.update(chunk)
                await upload.write(chunk)
            await upload.close()
            parts.append([upload.size, digest.hexdigest()])
    return parts
