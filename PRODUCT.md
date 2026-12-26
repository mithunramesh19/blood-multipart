# What belongs in Blood Multipart?

A Blood service needs to accept a file larger than the memory it can spare.
The library identifies boundaries and headers, then lets the service consume
payload slices as soon as they are safe to release. The service can write,
hash or reject each part. It must wait for completion before publishing an
upload. Start with the [public contract](PARSER.md).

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
   below and above the spool threshold. No FastAPI gain is established yet.
3. **Only then choose an extension boundary.** A Blood native binding keeps one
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
