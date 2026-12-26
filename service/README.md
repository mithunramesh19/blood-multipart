# Does a parser swap help Gradio's real upload route?

![Blood wins by input read size on Gradio uploads](gradio.png)

**Read size changed the outcome.** At 64 KiB per read, Blood won 29 of 36
paired requests. At 4 KiB it won 12 of 36. For one 2 MiB file, changing
the read size cut median elapsed time much more than changing parsers.
Measure the actual server's read sizes before recommending a swap.

[PR #13](../docs/UPLOADS.md) used a purpose-built FastAPI endpoint.
[PR #37](../formats/PRESSURE.md) streamed payloads directly into SHA-256.
Here an unmodified Gradio 5.49.1 application handles POST requests through
its own [upload route](https://github.com/gradio-app/gradio/blob/gradio%405.49.1/gradio/routes.py#L1682)
and [multipart handler](https://github.com/gradio-app/gradio/blob/gradio%405.49.1/gradio/route_utils.py#L572).
Gradio imports its own MultipartParser reference. Changing Starlette's
reference would leave this path untouched.

```mermaid
flowchart LR
  A[HTTPX ASGI stream] --> B[Gradio upload route]
  B --> C{Parser factory}
  C --> D[python-multipart]
  C --> E[Blood adapter]
  D --> F[Gradio callbacks]
  E --> F
  F --> G[Write, hash, seek and rename]
  G --> H[Return file paths]
  H --> I[Check names, order and bytes]
```

## Show me

Use the [native toolchain](../native/README.md#reproduce) on Linux x86-64 with
CPython 3.12. Gradio needs a separate environment from the other experiments.
Run from the repository root. No network listener or model is needed.

```sh
sh native/build.sh
sh service/smoke.sh
python -m service.report < service/uploads.jsonl
```

For a new measurement use a dedicated interpreter. The [harness](upload.py)
temporarily replaces Gradio's parser constructor and Python's temporary
directory for this process. Each request must instantiate the selected
parser exactly once. Keep this experiment isolated from live applications.

```sh
python -m venv /tmp/gradio-upload-env
/tmp/gradio-upload-env/bin/python -m pip install -r service/requirements.txt
/tmp/gradio-upload-env/bin/python -m service.upload > /tmp/gradio-upload.jsonl
python -m service.report < /tmp/gradio-upload.jsonl
```

## Results

[144 measured requests](uploads.jsonl) on shared Linux x86-64 with CPython
3.12.14, python-multipart 0.0.37 and Blood 0.0.23. After one warmup per
parser and setting, 12 serial pairs alternate who goes first. Each time
column is a median. The last column is the median of the 12 individual
Python/Blood time ratios. Values above one favor Blood.

| Files | Total payload | Read | Python ms | Blood ms | Blood wins / 12 | Paired ratio |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 256 KiB | 4 KiB | 7.25 | 7.76 | 5 | 0.903 |
| 1 | 256 KiB | 64 KiB | 2.18 | 2.01 | 11 | 1.096 |
| 1 | 2 MiB | 4 KiB | 49.48 | 58.53 | 2 | 0.839 |
| 1 | 2 MiB | 64 KiB | 9.48 | 10.13 | 8 | 1.067 |
| 32 | 2 MiB | 4 KiB | 61.50 | 63.43 | 5 | 0.932 |
| 32 | 2 MiB | 64 KiB | 18.77 | 16.69 | 10 | 1.110 |

For one 2 MiB file with 64 KiB reads, Blood won eight pairs but its
standalone median was slower. Pairing preserves which two timings were
neighbors. Both summaries matter on a variable shared host.

The clock covers HTTPX dispatch through the ASGI response, including file
handling. It excludes payload preparation and verification. We read back
all 1,632 files (204 MiB), checking every byte, name and order before
deleting outputs to prevent stale results. Each parser also rejected
a file one byte above 2 MiB with HTTP 413 and left no file behind.

The test uses warmed directories, prebuilt reads and one request at a time.
It cannot attribute a change to callback cost alone. Smaller reads can
also cause more asynchronous writes. Next capture the read distribution
under a real server and replay it alongside slower storage and concurrent
clients. This experiment excludes network, model inference and queue delay.
