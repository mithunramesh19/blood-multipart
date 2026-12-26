"""Benchmark-only FastAPI app. Choose one multipart parser per worker at startup."""
import hashlib
import os
from types import SimpleNamespace

from fastapi import FastAPI, Form, UploadFile
from starlette import formparsers


PARSER = os.getenv("PARSER", "python")
if PARSER == "blood":
    from native import MultipartParser

    # Starlette has no public multipart parser selector. Replace its module
    # reference once in this isolated worker, leaving python_multipart itself
    # untouched. Header options, URL-encoded forms, limits, spooling and file
    # cleanup still use Starlette's normal path. Re-test on Starlette upgrades.
    formparsers.multipart = SimpleNamespace(
        MultipartParser=MultipartParser,
        QuerystringParser=formparsers.multipart.QuerystringParser,
    )
elif PARSER != "python":
    raise ValueError("PARSER must be python or blood")

app = FastAPI()


@app.get("/health")
async def health():
    return {"parser": PARSER, "pid": os.getpid()}


@app.post("/upload")
async def upload(file: UploadFile, caption: str = Form()):
    # Both arms pay the same readback and hashing cost. A success response
    # describes the bytes the application received, even after a disk spill.
    digest = hashlib.sha256()
    size = 0
    while chunk := await file.read(64 * 1024):
        digest.update(chunk)
        size += len(chunk)
    return {
        "sha256": digest.hexdigest(),
        "size": size,
        "filename": file.filename,
        "caption": caption,
        "parser": PARSER,
    }
