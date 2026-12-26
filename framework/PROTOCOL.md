# Would switching the parser help a FastAPI user?

[Start with the illustrated walkthrough](WALKTHROUGH.md) for the storage threshold and the later one-client results.

Compare two long-lived, single-worker FastAPI servers over HTTP. Change only
the low-level multipart parser. Keep Starlette's form handling, UploadFile,
temporary storage, readback and SHA-256 identical. Include these costs because
a developer pays them even if boundary scanning becomes free.

![Two file sizes on opposite sides of the spool threshold](../docs/protocol.svg)

## What counts as a valid run

1. Generate one binary file and a caption per request using [fixture](protocol.py).
   Compare 256 KiB with 2 MiB to exercise both sides of Starlette's
   [spooling policy](https://www.starlette.io/requests/#request-files).
   Verify rollover in tests. A temporary file may still be in the OS page cache.
2. Warm both servers. Run one at a time and alternate which goes first over
   four rounds. At each of 1, 10, 50 and 100 clients, each client waits
   for its response before sending another upload. Send 100 uploads per
   round per server. This measures batches with a fixed client count.
   A slow response reduces offered load, so these tests cannot predict queues
   under a constant arrival rate.
3. Require HTTP 200 and verify the parser label, filename, caption, size and
   digest for **every** response. Stop and expose any failure. Never rank a
   partial run. Check parser construction independently in integration tests.
4. Time from sending the request through reading the response. Report file
   MiB per wall second, nearest-rank p50/p95/p99, and sampled server RSS
   including the interpreter. Retain individual timings and round order.
   Compare medians across rounds and show variation. With 100 observations
   p99 is sensitive to a single slow request. RSS can miss brief peaks.
5. Record versions, deployment and resource limits. Repeat on isolated
   hardware before generalizing. Never combine these results with CLI rates.

## Reproduce the input checks

From the repository root run `python -m unittest framework.test_protocol`.
Expect three passing tests. An independent MIME reader should recover both
files and the caption. Changing any response field must invalidate the result.

## Where this leads

Experiment C asks **when does faster parsing stop improving time to the
first searchable document?** Keep this endpoint as the upload baseline.
Later add extraction, chunking, embeddings and indexing one step at a time
on the same versioned folder. Record first searchable result and full import
time separately. File mix, downstream capacity and the smallest improvement
users care about remain open questions. These binary fixtures cannot answer them.
