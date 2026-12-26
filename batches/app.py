"""One process per parser and storage policy for the equal-byte experiment."""
import os

from fastapi import Form, UploadFile
from starlette.formparsers import MultiPartParser

from framework.app import PARSER, app, upload


# Starlette applies this class setting to every file in this worker. Never
# change it between concurrent requests. Keep the original 1 MiB default.
limit = int(os.getenv("SPOOL_MIB", "1"))
if limit not in (1, 4):
    raise ValueError("SPOOL_MIB must be 1 or 4")
MultiPartParser.spool_max_size = limit * 1024**2


@app.post("/batch")
async def batch(files: list[UploadFile], caption: str = Form()):
    results = []
    for file in files:
        # Reuse the verified 64 KiB readback path. Observe the actual spool
        # state rather than inferring it from the declared size or threshold.
        result = await upload(file, caption)
        results.append({
            "filename": result["filename"],
            "size": result["size"],
            "sha256": result["sha256"],
            "rolled": file.file._rolled,
        })
    return {"parser": PARSER, "caption": caption, "files": results}
