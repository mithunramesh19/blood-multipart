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

Expect eight passing tests. Warnings from the reference parser on malformed
fixtures are expected. The [callback harness](../parity/README.md) uses
python-multipart 0.0.37 in a single write as the reference. The native adapter
reads each body in chunks of 1, 2, 7, 31 and 65,536 bytes.

| Reference outcome | Bodies | Native checks passed | Required behavior |
|---|---:|---:|---|
| Accepted | 32 | 160 / 160 | Same ordered parts, headers and payload bytes |
| Rejected | 12 | 60 / 60 | Reject malformed input |
| Returned without completion | 3 | 15 / 15 | Explicitly reject truncation |

The seven other tests cover interleaving, cancellation, stale handles, invalid
boundaries, callback failure, reentry and byte-length integrity. These checks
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
  chunk. Many tiny parts incur repeated language crossings. Measure this before
  considering batched events or a compiled extension.
- **One parser per request.** Use `from native import MultipartParser`, pass
  `(boundary, callbacks)`, call `write(bytes)` sequentially, then `finalize()`.
  Call `close()` in a `finally` block for cancellation. Callback exceptions
  abort parsing and propagate. A weak finalizer covers abandoned instances.
  Discard provisional writes on failure.
- **Limit the compatibility claim.** Only the callbacks needed by Starlette
  are targeted. Keep [the core's header and boundary limits](../PARSER.md).
  Packaging wheels, other operating systems and the full python-multipart
  API remain open. A missing shared library fails at import.
