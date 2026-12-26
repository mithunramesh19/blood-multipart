# Follow one FastAPI upload

Read one section at a time. [PR #11](https://github.com/mithunramesh19/blood-multipart/pull/11)
defines the comparison. The measurements below came later from
[PR #13](https://github.com/mithunramesh19/blood-multipart/pull/13).

## 1 · Why 256 KiB and 2 MiB?

Imagine attaching a small receipt and then a larger report. Which one makes the
server create a temporary file? We chose two sizes far enough from the cutoff
to exercise each path reliably. Neither represents an average customer file.

![Two sizes around the threshold](../docs/protocol.svg)

The smaller file is a quarter of the threshold. The larger file is twice the
threshold. The [fixture](protocol.py) adds 204 bytes of multipart framing and
caption. Starlette counts the bytes of **each file** separately. Two 768 KiB
files in one request can both stay in memory. Many such files can use
substantial RAM even though each one stays below the threshold.

**Review question** — Can comparing these two uploads tell us the price of
rollover alone? No. The larger file also sends, reads and hashes eight times
as much data. To isolate rollover, keep the payload fixed and vary the spool
threshold in a controlled test.

## 2 · What actually happens at 1 MiB?

FastAPI requests a parsed form before calling our endpoint. Starlette feeds
each incoming chunk to the selected multipart parser. Its callbacks identify
file data, then Starlette writes that data to a spooled temporary file.

![One byte over the threshold moves the full file to temporary storage](../docs/rollover.svg)

1. At exactly 1,048,576 file bytes, the normal write path still uses an
   in-memory buffer. This setting controls storage. It does not reject larger uploads.
2. Starlette predicts when the next write will exceed the threshold and runs
   that write in a thread pool. CPython appends the chunk, creates a temporary
   file and copies the entire buffered content into it. A chunk may take the
   buffer well past the threshold before the copy.
3. Subsequent writes, seeks and reads use the thread pool. Starlette rewinds
   the completed upload. The endpoint reads 64 KiB at a time and hashes it.
   FastAPI closes the file after use. The OS can cache file pages in memory,
   so a rollover does not prove a physical disk write or a drop in RSS.

**Check the boundary.** The [integration test](https://github.com/mithunramesh19/blood-multipart/blob/8de53201a55dca61c340f3a4263738f192926026/framework/test_app.py)
checks one byte below, exactly at and one byte above the cutoff and verifies
closure. The expected rollover flags are false, false, true for both parsers.

See Starlette 1.11.2 [form handling](https://github.com/Kludex/starlette/blob/1.11.2/starlette/formparsers.py),
[UploadFile](https://github.com/Kludex/starlette/blob/1.11.2/starlette/datastructures.py)
and [CPython spooling](https://docs.python.org/3.13/library/tempfile.html#tempfile.SpooledTemporaryFile).

## 3 · Why did one client get less throughput?

One client sends a file, waits for the response, then sends the next file.
At 256 KiB, 100 uploads move 25 MiB. If those cycles take 0.5 seconds
altogether, throughput is 50 MiB/s. If they take 0.4 seconds it is 62.5 MiB/s.
A single client has no other upload in flight to cover a wait.

![Small file throughput per run](../docs/one-client.svg)

The [saved runs](https://github.com/mithunramesh19/blood-multipart/blob/8de53201a55dca61c340f3a4263738f192926026/framework/README.md)
gave eight-round median throughput of 66.9 MiB/s for Python and 56.6 for
Blood. The deficit was about 21% in the first run and 3% on repeat. Blood
even won the final two paired rounds. A precise 15% penalty is unsafe to generalize.

**What we can rule out** — The 256 KiB file never rolled over. Both workers
were warm. The timing included HTTP, parsing, storage, readback and validation.
The original experiment did not time each stage or log incoming chunk sizes.

## 4 · Does the size of each chunk matter?

A follow-up in the same Docker image fed the same 256 KiB request directly
to Starlette. Only the delivery chunks changed. Each cell shows two median
form-parse times in microseconds. Lower is faster.

| Input per write | Python | Blood |
|---|---:|---:|
| Whole request | 291 / 301 | 232 / 214 |
| 64 KiB | 215 / 227 | 154 / 147 |
| 4 KiB | 365 / 366 | 437 / 440 |

The winner flipped. Smaller chunks make the [adapter](https://github.com/mithunramesh19/blood-multipart/blob/8de53201a55dca61c340f3a4263738f192926026/native/__init__.py)
cross the Python–Blood boundary more often. Callback work and copying can also
change. These are candidate costs. This probe cannot identify which one caused
the HTTP result. Measure the real chunk distribution before changing buffering.
Larger buffers can add latency and multiply memory use across concurrent uploads.

### Reproduce the chunk probe

Use the [PR #13 Docker setup](https://github.com/mithunramesh19/blood-multipart/blob/8de53201a55dca61c340f3a4263738f192926026/framework/README.md)
at commit `8de5320`. Run from that checkout with both services started. This
runs in a separate process. It times form parsing and spooling, excludes HTTP
and verifies every file outside timing. Expect two medians per parser per
chunk size after dropping 20 warmups each. Timing varies by host.

```sh
docker compose -f framework/compose.yaml exec -T blood python - <<'PY'
import asyncio
from statistics import median
from time import perf_counter_ns
from starlette.datastructures import Headers
from starlette.formparsers import MultiPartParser, multipart
from framework.protocol import fixture
import native, python_multipart

mime, body, _ = fixture(256 * 1024)
headers = Headers({"content-type": mime})

async def measure(parser, size):
    chunks = [body[i:i+size] for i in range(0, len(body), size)]
    async def stream():
        for chunk in chunks:
            yield chunk
    multipart.MultipartParser = parser
    samples = []
    for i in range(220):
        start = perf_counter_ns()
        form = await MultiPartParser(headers, stream()).parse()
        elapsed = perf_counter_ns() - start
        try:
            assert form["caption"] == "Q4"
            assert await form["file"].read() == bytes(range(256)) * 1024
        finally:
            await form.close()
        if i >= 20:
            samples.append(elapsed / 1000)
    return round(median(samples), 1)

async def main():
    parsers = (python_multipart.MultipartParser, native.MultipartParser)
    for size in (len(body), 65536, 4096):
        for parser in (*parsers, *reversed(parsers)):
            print(size, parser.__module__, await measure(parser, size))

asyncio.run(main())
PY
```
