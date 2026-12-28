"""Hash each uploaded file while it is still arriving, without a temporary file.

    uvicorn fastapi_stream:app --app-dir examples
    curl -F note=hi -F file=@README.md http://127.0.0.1:8000/upload
"""

import hashlib

from fastapi import FastAPI, HTTPException, Request

from blood_multipart import MultipartError, read_parts

app = FastAPI()

MAX_FIELD = 64 * 1024
MAX_FILES = 1000


@app.post("/upload")
async def upload(request: Request):
    fields, files = {}, []
    try:
        async for part in read_parts(request.headers.get("content-type", ""), request.stream()):
            if part.filename is None:
                fields[part.name] = (await part.read(MAX_FIELD)).decode()
                continue
            if len(files) == MAX_FILES:
                raise MultipartError("Too many files")
            digest, size = hashlib.sha256(), 0
            async for chunk in part:
                # Send chunk to storage or a scanner here. Add your own size limit too.
                digest.update(chunk)
                size += len(chunk)
            files.append({"name": part.filename, "size": size, "sha256": digest.hexdigest()})
    except (MultipartError, UnicodeDecodeError) as error:
        # Undo anything already sent onward: this upload is not complete.
        raise HTTPException(400, str(error)) from error
    # Only now is the whole upload known to be intact.
    return {"fields": fields, "files": files}
