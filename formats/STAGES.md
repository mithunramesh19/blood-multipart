# Which stage is worth optimizing?

## 1 · Hold the file fixed

We took the same eight files around 2 MiB and changed only Starlette's
per-file spool threshold inside disposable Python processes. At 1 MiB they
roll over. At 4 MiB they stay in memory. Both paths check the same bytes and
run the same endpoint. The live services retain their default policy.

![Timing under two storage policies](../docs/formats-control.png)

Keeping the file in memory lowered the median in **all 16 paired comparisons
in each run**. The faster parser for the default path changed between runs.

| Parser | Run | 1 MiB threshold | 4 MiB threshold |
|---|---:|---:|---:|
| Python | 1 | 7.93 ms | 3.54 ms |
| Python | 2 | 21.28 ms | 5.36 ms |
| Blood | 1 | 25.10 ms | 4.92 ms |
| Blood | 2 | 13.44 ms | 2.85 ms |

Each table cell is the median across 80 serial requests (8 files × 10).
The chart shows each file separately. These are request times in a direct
application test. They exclude network transfer.

## 2 · Follow the time

![Request timing by stage](../docs/formats-stages.png)

This breakdown uses the normal 1 MiB threshold. Each bar shows mean elapsed
time across 20 requests from two runs, so a slow request can stretch it. The scale changes
between file sizes. The paired threshold chart above uses medians.

| Timer | Work included |
|---|---|
| Parser | Constructor, writes, synchronous callbacks and finalization |
| Write + seek | UploadFile writes, any rollover, rewind and thread scheduling |
| Read + hash | Endpoint invocation, file readback, SHA-256 and response dictionary |
| Other | Remaining time including HTTPX dispatch, framework validation, response handling, cleanup and timer overhead |

For files around 2 MiB that rolled over, **writes, rewind and the endpoint
together occupied 82–92%** of measured time. Parsing accounted for 2–10%.
Each percentage divides the sum of stage durations by total elapsed request
time for one parser in one run, pooled across the eight files. Even eliminating
parsing entirely would save under 10% here if everything else stayed constant.
The endpoint timer combines reading, thread scheduling, hashing and building
the result. Split those costs before choosing an optimization.

At 256 KiB, the unclassified remainder took 53–63%. We need finer timers
before assigning this time to any specific framework function.

The [probe](trace.py) uses HTTPX to call the FastAPI ASGI application
directly, one request at a time. It supplies 64 KiB chunks. The [HTTP
comparison](README.md) includes Uvicorn, sockets and concurrent work. Never
subtract one experiment from the other. The probe cannot establish what
caused the earlier single-client HTTP slowdown. Record actual incoming chunk
sizes and instrument the HTTP worker to answer that question.

## 3 · When would this design fail?

- Raising the threshold keeps more concurrent files in memory. The test
  changes buffering, copying, thread scheduling, reads and cleanup together.
  It cannot isolate hardware disk latency. Avoid a global increase until a
  memory-limited burst test passes.
- Streaming to a downstream sink could avoid a write and readback for some
  consumers. Others require a seekable file. Backpressure, cancellation and
  discarding incomplete output must be tested before bypassing UploadFile.
- Header-heavy batches may pay for many native calls. Test 1 × 2 MiB,
  2 × 1 MiB and 8 × 256 KiB at constant total bytes in fresh workers. Check
  both default and forced-in-memory storage to separate per-file costs from
  rollover. Log memory growth, request latency, errors and callback counts.
- For Experiment C, add extraction, chunking, embeddings and indexing
  incrementally. Measure first searchable document and full folder time.
  A fast upload could leave a slow extraction queue unchanged.

## Reproduce

Keep the [HTTP setup](README.md) running and use its same corpus, client
environment and HTTP output. From the repository root run

```sh
python -m unittest formats.test_trace
python -m formats.trace "$corpus" > /tmp/formats-trace.jsonl
python -m formats.trace "$corpus" > /tmp/formats-repeat.jsonl
python -m formats.stages /tmp/formats-http.jsonl /tmp/formats-trace.jsonl /tmp/formats-repeat.jsonl /tmp
```

The [first trace](../results/formats-trace.jsonl) and [repeat](../results/formats-repeat.jsonl) used the same image as
the HTTP measurements. The order is Python, Blood, Blood, Python in four
fresh interpreter processes. Each visit runs two warmups and five timed
requests per condition. The second visit reverses file and threshold order.
That gives two groups of five observations per parser and condition, not
ten independent process restarts. Only the large files have two thresholds.

Expect 480 timed responses per run. The report checks order, size, SHA-256 against
the HTTP input, actual rollover and timing arithmetic. The live test exercises
both storage paths. Run `python -m formats.stages` to replot the saved data.

## Eight concurrent uploads in a fresh process

After [building the native library](../native/README.md), install
`python -m pip install -r framework/requirements.txt` on Linux and run
`sh formats/burst.sh > /tmp/burst.jsonl` from the repository root.
Expect 16 rows, 128 verified responses. Run
`python -m unittest formats.test_burst` for the exact boundary and one byte over.
A missing rollover or unclosed file fails the run.

[Raw observations](burst.jsonl) on shared x86-64 Linux, CPython 3.12.14,
Blood 0.0.23. Each cell gives both passes in run order, reversing threshold
order on pass two. Each burst sends eight identical 2 MiB files.

| Parser | Spool limit | Burst ms | Process peak MiB |
| --- | ---: | ---: | ---: |
| Python | 1 MiB | 162 / 134 | 54 / 56 |
| Python | 4 MiB | 121 / 63 | 66 / 66 |
| Blood | 1 MiB | 240 / 126 | 54 / 55 |
| Blood | 4 MiB | 41 / 49 | 67 / 66 |

Keeping all eight files in memory saved time in each pair and cost about
10–12 MiB of peak RSS. The 256 KiB control never rolled and still varied
from 10 to 30 ms. Two cold passes cannot rank parsers or set a safe default.

Each new interpreter caps virtual address space at 1 GiB before creating
fixtures. RSS includes imports, shared client chunks and server allocations.
The timer covers concurrent ASGI sends through response completion including
hashing and cleanup. Each stream yields control before each 64 KiB chunk.
There are no sockets, warmups or external clients. Keep the default until
a representative workload justifies its memory cost.
