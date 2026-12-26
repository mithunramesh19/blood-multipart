# What does a callback actually copy?

![Traced Python peak and throughput for each parser and sink](borrow.png)

[The threaded sink](../formats/PRESSURE.md) hashed a Python memoryview.
[Batching](README.md#batching-native-events) already lets Blood return offsets
into bytes owned by Python. Does creating a view from those offsets justify
a change to consumers that take ordinary bytes slices?

**Use a view when a synchronous sink needs a low allocation peak.** For a
single file with 64 KiB reads, Blood's median traced peak dropped from 66.7
to 3.2 KiB. Its view was faster in just three of six paired rounds. Across
both parsers and all four shapes views beat slices in 21 of 48 comparisons.
Keep the parser API and timing defaults unchanged.

```mermaid
flowchart LR
  A[Immutable input] --> B[Parser callback with start and end]
  B --> C[Slice can reuse the whole bytes object]
  B --> D[Copy always allocates payload bytes]
  B --> E[View keeps the backing object alive]
  C --> F[Update SHA-256 now]
  D --> F
  E --> F
```

A memoryview retains the immutable Python buffer even after the parser
finishes. The [tests](test_borrow.py) read views after finalization and
release them explicitly. Keeping a tiny view in a queue can pin a whole read.
A consumer that needs to retain a small span may prefer a copy. These tests
do not grant extra lifetime to any raw pointer inside Blood.

## Show me

Follow the [native build prerequisites](README.md#reproduce), then run

```sh
sh native/build.sh
python -m unittest native.test_borrow
python -m native.borrow > /tmp/borrow.jsonl
```

The [trial](borrow.py) takes the same seeded 2 MiB payload as the threaded
experiment, splits it into one or 256 files and cuts the framed body into
4 or 64 KiB reads. Every pass checks completion, all part sizes and the
SHA-256 digest of ordered payload bytes. CI discovers the tests under
`native`, including one-byte reads, corrupted data and truncation.

## Compare the three policies

Read each triple as **ordinary bytes slice / forced copy / memoryview**.
The last column counts rounds in which a view was faster than a slice.
Results come from [144 rows](borrow.jsonl) on shared Linux x86-64 with
CPython 3.12.14, python-multipart 0.0.37 and Blood 0.0.23.

| Files | Read KiB | Parser | MiB/s | Callback bytes copied in KiB | Peak traced KiB | Wins / 6 |
|---:|---:|---|---|---|---|---:|
| 1 | 4 | python | 522 / 516 / 486 | 16.0 / 2048.0 / 0.0 | 6.2 / 6.5 / 2.6 | 1 |
| 1 | 4 | blood | 611 / 548 / 578 | 55.9 / 2048.0 / 0.0 | 7.3 / 11.2 / 7.3 | 1 |
| 1 | 64 | python | 800 / 763 / 748 | 64.0 / 2048.0 / 0.0 | 66.1 / 66.4 / 2.6 | 3 |
| 1 | 64 | blood | 1106 / 1191 / 1200 | 64.0 / 2048.0 / 0.0 | 66.7 / 67.1 / 3.2 | 3 |
| 256 | 4 | python | 293 / 288 / 308 | 1028.0 / 2048.0 / 0.0 | 16.3 / 16.5 / 12.7 | 4 |
| 256 | 4 | blood | 405 / 413 / 415 | 1028.0 / 2048.0 / 0.0 | 19.7 / 19.9 / 16.1 | 2 |
| 256 | 64 | python | 406 / 405 / 383 | 2048.0 / 2048.0 / 0.0 | 20.5 / 20.7 / 12.8 | 3 |
| 256 | 64 | blood | 727 / 731 / 790 | 2048.0 / 2048.0 / 0.0 | 20.9 / 21.1 / 13.2 | 4 |

Each cell reports the median across all six policy orders, alternating
parser order. After one warmup each timed group uses the median of seven
sequential uploads. The clock includes parser creation, callback accounting,
hashing, validation and teardown. It excludes fixture setup, network, disk
and downstream AI. A separate untimed pass per row records peak Python
allocation via tracemalloc. It excludes prebuilt inputs and native memory.
Callback copy volume counts bytes handed to the sink as a distinct bytes
object. Internal suffix joins and view metadata are outside that count.

The 256-file case makes a slice copy much more often. With 64 KiB reads
every callback selected only a subrange. The next test should bound the
number of queued views while delaying consumers and measure live backing
buffers, cancellation and process RSS before recommending asynchronous reuse.
