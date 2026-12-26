# Blood Multipart product direction

**Build a native streaming multipart parser that Python developers can use
in existing FastAPI applications.** Blood is the implementation language.
A developer should be able to install a wheel, keep the same upload endpoint
and use ordinary browser FormData without learning Blood or running a second
service.

This is a product goal. Today the [Blood core](pkg/multipart/) works with a
CLI and a benchmark worker. Python supplies the reference parser and test
harness. The [Python prototype](native/README.md) calls Blood directly on Linux.
The [FastAPI comparison](framework/README.md) measures a pinned integration.
There is no Node.js binding, published package or general
FastAPI speedup guarantee.

## What success looks like

A developer can switch an existing FastAPI endpoint to the native parser with
a documented, reversible change. The same requests yield the same fields,
files and expected errors, with any deliberate differences documented.
Repeated end-to-end tests show a useful improvement in throughput, memory
or latency and report regressions. A 10× result on a synthetic workload is
a research observation, not a release criterion.

## Sequence

1. **Python first.** Prove that CPython can call the Blood core safely. A
   small C ABI is a candidate. Test construction, feeding chunks, completion,
   cancellation and cleanup. Specify who owns each buffer, how long offsets
   remain valid and how callback failures cross the language boundary.
   Measure the cost of each crossing before choosing per-event callbacks or
   batches. Keep the existing parser if the adapter is the bottleneck.
2. **FastAPI adoption.** Test a wheel in a clean environment. Compare the
   ordinary Starlette upload path with the adapter under identical conditions.
   Document the smallest integration change and how to revert it. Only call it
   a drop-in replacement if existing applications pass unchanged.
3. **Node.js next.** Reuse the core once the native interface is proven.
   Evaluate Node-API, stream backpressure and cancellation independently.
   Frontend frameworks already send standard HTTP multipart requests.
4. **Later expansions.** A standalone upload service could support backends
   without bindings, at the cost of another deployment and network hop.
   An AI ingestion application could consume completed parts for extraction
   and indexing. Neither is a prerequisite for the Python library.

## Product boundary

The library has no networking, filesystem or Python dependency. Its input is
an already identified multipart body plus its boundary. The first consumer
is the CLI. The second is a deliberately narrow HTTP worker. Docker, Python
and the web graphs form the test harness. An application owns authentication,
backpressure, total byte and part limits, safe filenames, storage and cleanup.

## Decisions before a stable release

1. **Check interoperability.** Compare each event and exact output with real browser
   bodies and more than one parser. Keep strict completion. Settle malformed
   preambles, diagnostic offsets, default part limits and cancellation with
   actual consumers. Validate bounded retained bytes under arbitrary chunking.
2. **Prove a useful integration.** Test an actual FastAPI endpoint with Starlette
   UploadFile against an adapter on the same server. Compare the same file count,
   validation, spooling threshold, storage, cleanup and concurrency. Record first
   completed part, event-loop delay, CPU, p99 and errors. Include files just
   below and above the spool threshold. Separate this benchmark from any claim about other applications.
3. **Review the binding after integration tests.** A Blood native binding keeps one
   implementation but must prove ownership, lifetime and error handling across
   Python. A Rust parser is a useful independent baseline, at the cost of another
   toolchain. A new Rust implementation would not establish Blood's contribution.
4. **Profile before tuning.** Measure copies before adding a ring buffer or
   memoryview. Borrowed buffers must stay valid until an asynchronous sink has
   finished. Test storage and queueing before io_uring or adaptive limits.
   Compare default and tuned sockets independently. Changing HTTP versions,
   client deduplication and server code together would hide the cause.
5. **Keep AI ingestion downstream.** A separate example can mix Markdown, JSON
   and PDFs, with a slow consumer and explicit memory limits. Measure time to
   first completed part separately from text extraction and first embedding.
   Those stages are outside a multipart parser.

## Evidence and open risks

[Starlette's request handling](https://www.starlette.io/requests/#request-files)
limits files and fields. [FastAPI's file guide](https://fastapi.tiangolo.com/tutorial/request-files/)
describes spooling. [RFC 7578](https://www.rfc-editor.org/rfc/rfc7578)
is the format reference. The [measurements](results/README.md) cover a subset
of parser behavior and local HTTP costs. They do not prove RFC conformance,
a hard memory ceiling, or a speedup across deployment environments.

Do not publish a stable release until the public API, license, compatibility
policy and limits have been reviewed. Any consumer must be able to stop
accepting input on error and discard provisional output.
