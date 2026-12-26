# How many uploads should run at once?

![Two and eight workers compared on throughput and service latency](pressure.png)

**Start with two threads for the next streaming experiment.** At two threads,
Blood delivered 1.58× the Python parser's median throughput with the same
streaming SHA-256 sink. Blood finished the burst's 95th percentile upload
sooner in all six paired runs. Increasing Blood to eight threads barely
changed median throughput and increased service p95 from 2.51 to 15.42 ms.
One eight-thread pair favored Python. Keep the raw runs, including slow ones.

[PR #11](../docs/UPLOADS.md) picked 2 MiB to force a spool rollover.
[PRs #16 and #23](../docs/SEARCH.md) exposed the memory cost of keeping
files and the tail cost of concurrent ingestion. Here we remove disk, HTTP,
Starlette and AI to ask what happens when the consumer can use bytes once.

```mermaid
flowchart LR
    A[128 uploads ready] --> B{4 MiB retained payload limit}
    B -->|buffer| C[2 workers x 2 MiB]
    B -->|stream| D[1, 2 or 8 workers]
    C --> E[Hash after finalization]
    D --> F[Hash borrowed callback views]
    E --> G[Check digest, size and final events]
    F --> G
```

## Read the results

Each entry is the median of six fresh Linux processes per configuration,
alternating which parser ran first. Each process handles one 256 MiB burst.
Service starts when a worker takes the request. Completion starts at the
common burst arrival, including thread startup, submission and waiting.
Each p95 is the 122nd ordered observation among 128. Throughput ends at
the last completion. RSS includes runtime, input and warmup.

| Sink | Threads | Parser | MiB/s | Service p95 ms | Completion p95 ms | Peak RSS MiB |
|---|---:|---|---:|---:|---:|---:|
| buffer | 2 | python | 1274 | 5.78 | 191.4 | 18.26 |
| buffer | 2 | blood | 1621 | 3.80 | 151.6 | 19.29 |
| stream | 1 | python | 691 | 3.55 | 354.7 | 14.25 |
| stream | 1 | blood | 1001 | 2.71 | 245.2 | 15.31 |
| stream | 2 | python | 1319 | 4.75 | 183.7 | 14.25 |
| stream | 2 | blood | 2080 | 2.51 | 117.2 | 15.31 |
| stream | 8 | python | 996 | 25.68 | 235.9 | 14.38 |
| stream | 8 | blood | 2067 | 15.42 | 121.5 | 15.43 |

The 4 MiB budget covers only file bytes retained by the sink. With
known 2 MiB payloads, the buffered sink admits two of eight requested workers.
Streaming keeps no file between callbacks. Both paths feed the same bytes
to SHA-256, in different call sizes. This changes scheduling too. At two
workers Blood's streaming path saved about 4 MiB of peak RSS versus buffering,
but used about 1 MiB more than Python streaming.

Each CLI child also sets a 256 MiB Linux **virtual address space** limit.
That ceiling includes thread stack reservations and mappings. It is separate
from measured RSS. Shared immutable 64 KiB blocks rotate in 32 orders.
Headers and closing boundaries arrive separately. This cache-friendly input
excludes network buffers and slow senders. Rejection or corruption aborts
the run. No production admission policy changed.

## Show me

Use the [native setup](../native/README.md#reproduce). The recorded host ran
CPython 3.12.14, python-multipart 0.0.37 and Blood 0.0.23 on a shared AMD EPYC
9V74 with a four-CPU quota. See the [48 original rows](pressure.jsonl).

```sh
sh native/build.sh
python -m unittest formats.test_pressure
MALLOC_ARENA_MAX=2 python -m formats.pressure blood stream 2
sh formats/pressure.sh > /tmp/pressure.jsonl
```

CI checks budget admission, corruption, truncation and both parsers at eight
workers. Timings vary with scheduling. The next test should repeat two versus
eight workers with independent, uneven request streams and actual spool
rollovers before deciding whether to change the server.
