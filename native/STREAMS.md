# How long does an upload wait for its reader?

![Completion at two requested send buffer sizes, independent scales](streams.png)

[PR #11](https://github.com/mithunramesh19/blood-multipart/pull/11)
chose payloads on opposite sides of the spool threshold. Send both
payloads over one loopback TCP connection here. A digest sink replaces
the spool so that transport stalls stay visible. No HTTP, disk or AI work.

```mermaid
flowchart LR
  A[8 senders] --> B[TCP loopback]
  B --> C[Async reader]
  C --> D[Python or Blood]
  D --> E[Stage part digests]
  E --> F{Complete and exact?}
  F -->|Yes| G[Publish both]
  F -->|No| H[Discard]
  C -. slow reads stall drain .-> A
```

## Show me

From the root with Python 3.12 and [the native toolchain](README.md):

```sh
python -m pip install --require-hashes -r parity/requirements.txt
sh native/build.sh
python -m unittest native.test_streams
python -m native.streams --report < native/streams.jsonl
python -m native.streams --smoke > /tmp/smoke.jsonl
python -m native.streams > /tmp/streams.jsonl
python -m native.streams --report < /tmp/streams.jsonl
```

[The experiment](streams.py) starts eight connected sockets before
timing each request. Two senders write 64 KiB chunks, two cycle through
1/32/4 KiB, two pause 1 ms after each 64 KiB. The seventh half-closes
after the 2 MiB payload without sending the closing boundary. The eighth
sends only the 256 KiB part and the next header. We cancel its consumer
task once the first digest is staged. Each failure must leave one correct
private digest and no published output. Python can finalize incomplete
data silently, so both parsers require an explicit end event. Success
requires EOF, two correct SHA-256 digests in order and parser completion.

The slow sink waits 1 ms after each read of up to 64 KiB. TCP may split
or coalesce writes. The asyncio reader limit is 64 KiB, writer high/low
watermarks 64/16 KiB. Socket sizes are requests to SO_SNDBUF. Linux may
cap or double them. A shared event loop runs both ends. Total drain time
includes scheduling and all calls to await writer.drain(). It measures
sender waiting inside the upload interval and cannot be added to it.

## What moved the result?

[Saved run](streams.jsonl) on shared Linux with CPython 3.12.14. Each
row pools 48 successful requests across eight bursts with alternating
parser order. The request clock runs from the start of the sender until
both ends finish. p95 uses the nearest rank. All times are milliseconds.

| Socket request | Parser | Sink wait | Median | p95 | Median drain |
| --- | --- | ---: | ---: | ---: | ---: |
| 32 KiB | Python | 0 | 806.84 | 1047.64 | 778.92 |
| 32 KiB | Blood | 0 | 798.20 | 1068.54 | 796.06 |
| 32 KiB | Python | 1 | 837.67 | 1030.02 | 833.79 |
| 32 KiB | Blood | 1 | 859.34 | 1114.66 | 851.14 |
| 256 KiB | Python | 0 | 81.59 | 149.18 | 21.29 |
| 256 KiB | Blood | 0 | 55.00 | 121.03 | 26.83 |
| 256 KiB | Python | 1 | 80.14 | 112.69 | 29.73 |
| 256 KiB | Blood | 1 | 81.26 | 91.20 | 28.38 |

384 requests published both digests. All 64 truncations and 64 cancellations
published nothing. The larger socket request cut median drain time by
over 95% in every matched setting. Blood had the lowest median on the
large socket without sink delay. With the delay both medians were near
81 ms. These timings mix parser cost, TCP behavior, digest work, producer
pacing and scheduling. The socket settings always run in the same order.
Avoid inferring a universal socket size or parser win. Repeat with separate
client and server processes, randomized buffer order and an actual slow
storage sink before setting production limits.
