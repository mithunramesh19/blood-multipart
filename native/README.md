# PR 12 · Can a Python request use Blood directly?

A Python server can now feed an incoming request to the existing [Blood
parser](../pkg/multipart/parser.blood) in its own process. No worker process,
socket or temporary file sits between them. This experiment checks correctness.
The next comparison must measure the whole FastAPI request, including storage.

## Reproduce

Use Linux x86-64, Blood 0.0.23, Clang and LLD 19, and an isolated CPython
environment. From the repository root run

```sh
python -m pip install --require-hashes -r parity/requirements.txt
sh native/build.sh
python -m unittest -v native.test_native
```

Expect ten passing tests. Warnings from the reference parser on malformed
fixtures are expected. The [callback harness](../parity/README.md) uses
python-multipart 0.0.37 in a single write as the reference. The native adapter
reads each body in chunks of 1, 2, 7, 31 and 65,536 bytes.

| Reference outcome | Bodies | Native checks passed | Required behavior |
|---|---:|---:|---|
| Accepted | 32 | 160 / 160 | Same ordered parts, headers and payload bytes |
| Rejected | 12 | 60 / 60 | Reject malformed input |
| Returned without completion | 3 | 15 / 15 | Explicitly reject truncation |

The nine other tests cover interleaving, cancellation, stale handles, invalid
boundaries, batched delivery, callback failure ordering, reentry and byte-length integrity. These checks
leave error offsets and provisional callbacks before rejection unspecified.

## Decisions and costs

- **Reuse the parser.** [Three exports](bridge.blood) use Blood's
  [C ABI](https://github.com/anomalyco/blood/blob/v0.0.23/docs/guide/ffi.md)
  and generation-checked handles. Only this adapter gets FFI permissions.
  Build against the pinned compiler and restart consumers after rebuilding.
- **Borrow one buffer per call.** [ctypes](https://docs.python.org/3/library/ctypes.html#ctypes.CDLL)
  releases the GIL for each native call. Python owns the bytes and dispatches
  callbacks after Blood returns. Header and data offsets refer to that callback's
  buffer. Incomplete input can require concatenating a suffix with the next
  chunk. Each parser now reserves 1 KiB for 32 events. See [the comparison](#batching-native-events).
- **One parser per request.** Use `from native import MultipartParser`, pass
  `(boundary, callbacks)`, call `write(bytes)` sequentially, then `finalize()`.
  Call `close()` in a `finally` block for cancellation. Callback exceptions
  abort parsing and propagate. A weak finalizer covers abandoned instances.
  Discard provisional writes on failure.
- **Limit the compatibility claim.** Only the callbacks needed by Starlette
  are targeted. Keep [the core's header and boundary limits](../PARSER.md).
  Packaging wheels, other operating systems and the full python-multipart
  API remain open. A missing shared library fails at import.

## Batching native events

Rebuild before importing the new Python adapter. The experimental ABI replaces
`mp_step` with `mp_batch`. Each call borrows the input, claims a handle once,
and fills up to 32 records of four 64-bit words. The adapter dispatches
callbacks in order after the handle is restored. A partial marker stops
the batch and remains in Python until the next write. If a callback raises,
the parser closes and later events in that batch are discarded. This can
do some speculative work before discovering a callback failure.

Compare the two builds from the repository root with the same environment
as above. Use only a trusted baseline worktree. The benchmark imports both
adapters and their native libraries into one interpreter. It requires a
clean checkout at the pinned revision and python-multipart 0.0.37. Build
the library in that checkout as well, since Git ignores compiled artifacts.

```sh
git worktree add --detach ../blood-event-baseline e862c43
(cd ../blood-event-baseline && sh native/build.sh)
sh native/build.sh
python -m unittest native.test_native
python -m native.bench_events ../blood-event-baseline > /tmp/events.jsonl
```

[Raw run](events.jsonl) on shared x86-64 Linux, Python 3.12.14, Blood
0.0.23, python-multipart 0.0.37. Each parser gets one warmup per input.
The table reports the median of six visit medians in milliseconds, with all
six parser orders and five timed uploads per visit. This is 360 timed uploads
and 12 warmups. Every upload must produce all 2 MiB of file bytes in order
and emit an end callback. The timer covers setup, parsing, payload assembly
and finalization. Chunk generation and verification are outside the timer.

| Parts | Read KiB | Python | Original Blood | Batched Blood |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 4 | 2.019 | 1.817 | 1.433 |
| 2 | 64 | 1.138 | 0.391 | 0.376 |
| 256 | 4 | 6.433 | 6.479 | 3.324 |
| 256 | 64 | 4.654 | 4.829 | 1.570 |

The largest improvement occurred when many headers and boundaries fit in
one read. Two large parts often give the bridge just one event per read,
leaving little to batch. The fixture uses repeated bytes and no header
callbacks. HTTP, storage, inference and retrieval are outside this comparison.
