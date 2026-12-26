# Can a mismatch also start a delimiter?

[Issue #27](https://github.com/mithunramesh19/blood-multipart/issues/27)
asks about a file ending in `DATA\r\n--A` followed by the next part's
`\r\n--ABC\r\n`. The second CR breaks the first match and begins the
real delimiter. Losing that byte silently corrupts the transition.

[Checks](../test_boundaries.py) require the exact payload sequence, part
begins, part ends and final completion. The fixtures cover the transition
above, closing instead of continuing, ordinary mismatches, consecutive CRs,
a false closing suffix and a truncated final delimiter. Each runs in one
write, at every internal two-write split and one byte per write. Callback
sizes can differ. For truncation, Python returns without an end event and
Blood raises on finalization. Both must leave the final part unfinished.

## Reproduce

Use the [native environment](../README.md) with Blood 0.0.23 on Linux x86-64,
Clang and LLD 19, and python-multipart 0.0.37. Run from the repository root.

```sh
sh native/build.sh
python -m unittest native.test_boundaries
sh native/boundaries.sh > /tmp/boundaries.jsonl
```

The unit test needs only the existing bridge and compares it with Python.
The experiment builds three release libraries from temporary copies,
leaving the working tree and normal parser unchanged. It imports all
three and runs the same 834 chunk schedules per implementation before timing any upload.

- **baseline** uses the existing substring search, retaining potential
  partial matches in the caller's input buffer.
- **state** adds a Matching phase carrying prefix progress across reads.
  Only resuming this phase preserves the counter.
- **counter** keeps the phase in Body and carries the prefix length there.

Both prototypes use [the same scanner](body.txt) and [staging code](stage.py).
They skip to CR, compare successive bytes and reconsider a mismatch as
the next potential CR. The marker cannot contain an internal CR. Complete
candidates after a data prefix are revisited once after emitting that prefix.
The body scan uses linear work in input length and one counter
across calls. Adapter concatenation can still copy the retained prefix on
each read. The baseline may rescan a suffix proportional to boundary length
on each input read. These prototypes reuse the existing delimiter suffix,
padding, header and callback logic.

## Measurement

Each upload contains a 16 KiB or 1 MiB payload. Ordinary blocks contain
only `x`. Near-match blocks end every 1 KiB with CRLF, two hyphens and
all but the final boundary character. Boundaries are three or 64 copies
of `A`. Send the header and closing bytes separately from the 1 or 16 KiB
payload reads. Match failures at read edges exercise the resume path.

Each of 16 settings gets one warmup per implementation and eight timed
rotations of all four parsers. Every parser occupies each position twice.
The timer includes parser setup, payload copying into the consumer,
buffer accounting and finalization. It excludes fixture generation and
verification of payload and events. Rates count payload MiB per second.
Peak buffered bytes means payload bytes supplied but still absent from
data callbacks at the end of a payload write. This measures logical retention.
It excludes consumed headers, closing delimiter,
application output, transient copies and any parser storage for the marker.

## Result

[All 16 settings and individual rates](run.jsonl) on shared Linux x86-64,
CPython 3.12.14, Blood 0.0.23. Below are median MiB/s for the 1 MiB payload
with repeated near matches, rounded to the nearest integer.

| Boundary bytes | Read KiB | Python | Blood baseline | State | Counter |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 1 | 186 | 264 | 258 | 257 |
| 3 | 16 | 1374 | 2914 | 3176 | 3203 |
| 64 | 1 | 249 | 290 | 324 | 299 |
| 64 | 16 | 1836 | 3253 | 3051 | 1824 |

All 3,336 correctness schedules and 512 timed uploads passed. All four
implementations withheld zero payload bytes on ordinary input and at most
six or 67 bytes on near matches for the short or long marker respectively.
Neither candidate improved retention. The counter led on the short marker
at 16 KiB but trailed the baseline on the long marker at the same read size.
Keep the existing parser. Repeat on isolated hardware and more varied data
before treating a single shared-host throughput difference as durable.

## What CI protects

Run `python -m native.boundary.report < native/boundary/run.jsonl` after
building the bridge. In this run the baseline led three settings, the
explicit state seven and the counter six. Each setting counts once,
regardless of payload size or margin. Those counts do not predict a
particular service workload.

The current-revision job checks saved medians, runs the split regressions
and rebuilds all three versions in temporary directories. It rejects
incomplete or reordered records, inconsistent medians and withheld payload
beyond the possible marker prefix. Timings are reported without a speed
threshold. Next, isolate suffix copying by feeding the 64-byte marker a
byte at a time and tracking copied bytes separately from retained bytes.
