# Blood Multipart

**Work on an upload while it is still arriving.** This is a Python package that reads
file uploads and hands your app each piece as it comes in, so you can hash it, scan
it or send it to storage without saving a temporary file first.

When a browser uploads files, it packs them into one stream with marker lines between
them, a format called `multipart/form-data`. Something has to find those
markers and pull the fields and files apart. In most FastAPI apps that is
[python-multipart](https://github.com/Kludex/python-multipart). Here it is a small
parser written in [Blood](https://github.com/anomalyco/blood), a compiled language,
and checked against python-multipart on every change.

```python
from blood_multipart import MultipartError, read_parts

@app.post("/upload")
async def upload(request: Request):
    async for part in read_parts(request.headers["content-type"], request.stream()):
        async for chunk in part:
            ...  # part.name, part.filename, and bytes as they arrive
    return {"ok": True}  # only reached if the whole upload arrived intact
```

**Status:** an experiment for Linux x86-64. It is not published on PyPI.

## Try it

You need Linux x86-64 with glibc 2.34 or later, Python 3.11 or later with its C headers
(`python3-dev` on Debian and Ubuntu),
[Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25) on your `PATH`, and Clang 16 or later.

```sh
sh python/build.sh --wheel
python3 -m venv .venv
.venv/bin/pip install dist/blood_multipart-*.whl fastapi uvicorn
.venv/bin/uvicorn fastapi_stream:app --app-dir examples
```

Then, in another terminal:

```sh
curl -F note=hi -F file=@README.md http://127.0.0.1:8000/upload
```

The reply lists the field and the file's size and SHA-256. [The example app](examples/fastapi_stream.py)
is short and shows error handling and limits. The installed package needs neither Blood nor Clang.

## The SDK

The SDK is the `blood_multipart` Python package. It has two entry points, and a switch for aiohttp.

**`read_parts(content_type, chunks)`** is the one to use in a new app. It accepts any
async source of bytes and yields a `Part` for each field or file:

| On a part | What it is |
| --- | --- |
| `async for chunk in part` | Its bytes, as they arrive |
| `await part.read(limit)` | All of it, or an error if it is over `limit` bytes. Good for form fields |
| `part.name`, `part.filename` | The names the client sent. `filename` is `None` for a form field |
| `part.content_type`, `part.headers` | The part's own headers, with lower-case names |

**`MultipartParser(boundary, callbacks)`** has the same callbacks, `write` and `finalize`
as python-multipart's class, for code already written that way. The tests run
FastAPI forms and Gradio uploads through it.

Both raise `MultipartError` for a malformed or cut-off upload, and both take
`max_header_count` (8) and `max_header_size` (4,224 bytes).

**In an aiohttp app**, such as ComfyUI, one line switches form uploads over. Handlers keep calling
`request.multipart()` or `request.post()` as before:

```python
from blood_multipart.aiohttp import blood_uploads

app = web.Application(middlewares=[blood_uploads])
```

It returns aiohttp's own kinds of reader, works with aiohttp 3.11 to 3.14, and decodes base64
parts. **It refuses some uploads that aiohttp reads:** parts that are themselves multipart, parts with more than
16 headers, and header lines ending in a bare line feed. If your clients send those, keep aiohttp's reader.

You can also [use the parser directly from Blood](docs/blood-api.md).

## What your app still has to do

- **Treat results as provisional until the loop ends.** A cut-off upload can only be
  noticed at its end. If `MultipartError` is raised, undo what you already sent onward. The loop
  only ends normally if the whole upload arrived, even when your app catches a timeout and goes on.
- **Set size limits.** The package limits headers, not file sizes, the number of parts or the total.
- **Never use `filename` as a path.** The client chose it.

## How it differs from python-multipart

- **It refuses incomplete uploads.** If the closing marker is missing, python-multipart
  finishes without an error, and a FastAPI form can answer `200 OK` with a file missing. This
  package raises an error. An app that calls python-multipart directly can add the same check in a
  few lines, and a dropped connection is noticed with either one.
- **It notices a damaged first boundary.** If that hides every file, python-multipart can report an
  empty upload. `read_parts` and the aiohttp reader raise an error. If a later boundary is intact,
  the parts before it are still skipped without an error.
- **It covers less.** It replaces the low-level parser only. Outside aiohttp there is no form object,
  temporary file handling, or base64 and quoted-printable decoding.
- **It is not a drop-in for FastAPI's `UploadFile`.** FastAPI has no setting for the parser. Use
  `read_parts` with the raw request instead.

Both refuse a header continued on a second line, and an upload whose first byte is a hyphen that
does not start the boundary.

## Is it faster?

That is still being measured, and independent tests check the results. This section will give
figures once they repeat, with the scripts that produce them, including the cases where
python-multipart wins.

Any gain should be largest where parsing is a big share of the work, such as many small files
or uploads checked as they arrive. For an ordinary upload form, expect little difference
and use python-multipart.

## How it is built

| Folder | What is in it |
| --- | --- |
| [`pkg/multipart`](pkg/multipart/parser.blood) | The parser, in one Blood file, and its tests |
| [`native`](native/bridge.blood) | The thin layer that lets Python call it, in Blood and about 180 lines of [C](native/python.c) |
| [`python`](python/blood_multipart) | The Python package and its tests |
| [`examples`](examples/fastapi_stream.py) | The FastAPI app above |
| [`app`](app/main.blood) and [`parity`](parity/README.md) | A command-line reader, and the comparison with python-multipart that uses it |

[The decisions behind it, in plain words](docs/decisions.md) explains why it works this way.

To run the tests:

```sh
blood test
blood build app.main --release -o blood-multipart
python3 -m pip install python-multipart==0.0.37 fastapi httpx aiohttp
python3 parity/check.py ./blood-multipart
sh python/build.sh
PYTHONPATH=python python3 -m unittest discover -s python/tests
```

They compare 50 sample uploads at five read sizes and 20,000 random uploads with
python-multipart 0.0.37. Every header, byte and part must match.

## Licence

[Apache 2.0](LICENSE). The sample uploads in `parity/fixtures` come from python-multipart,
under [the same licence](parity/fixtures/LICENSE.txt).
