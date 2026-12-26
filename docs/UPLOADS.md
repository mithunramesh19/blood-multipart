# From upload bytes to FastAPI storage

Start with the question each clock answers. A fresh process pays for startup.
A persistent worker pays for connections and queues. A FastAPI upload also
pays for temporary storage and reading the file back. Throughput ratios below
divide Blood by Python within the same experiment.

Run each check from the root of the indicated revision. For example, after
fetching the branches, use `git worktree add --detach ../check-01 fd443e0`
and enter that directory for #1. Use a new directory for each revision.
Use Linux x86-64, an isolated CPython 3.12 environment, Blood 0.0.23 with
Clang and LLD 19 for local builds, and Docker with Compose v2 for containers.
For #1, #5 and #12 install `python -m pip install -r parity/requirements.txt`.
For #6, #8 and #9 build the image **on each revision** with
`docker build -t upload-check .` before running the indicated command.

## Preserve the original bytes

### [#1](https://github.com/mithunramesh19/blood-multipart/pull/1) Define a complete upload

`tests/parity` · `fd443e0`. A delimiter can straddle reads. Combine adjacent
data callbacks while preserving header order, duplicates and part boundaries.
Three of 47 bodies left Python 0.0.37 without a completion event. Require
Blood to reject those bodies even when Python returns silently.

Run `python parity/check.py --oracle-only` for 235 Python checks across five
read sizes. Then try irregular read sizes against Blood on the combined branch.

### [#2](https://github.com/mithunramesh19/blood-multipart/pull/2) Stream events from a bounded buffer

`feat/parser` · `a61b2d5`. Retain unresolved bytes between reads. Limiting
each part to eight headers of 4,224 bytes bounds storage and can exclude
legitimate requests. Callers must discard provisional output on failure.

```sh
blood test
blood build --release -o blood-multipart
printf '%b' '--edge\r\n\r\nabc\r\n--edge--' | ./blood-multipart edge 11
```

Look for data events forming `616263` and a final `F`. Remove the last hyphen
to check that Blood exits 1 without `F`. Next, test the ninth header and the
first byte past the header limit.

**Where the branches meet.** Both PRs start from `main`. The
[integration commit](https://github.com/mithunramesh19/blood-multipart/commit/00961a2)
on `integration/verified` combines the earlier #1 harness at `7913876` with
#2 at `a61b2d5`. On that revision install the #1 requirements, repeat the
#2 build and run `python parity/check.py ./blood-multipart`. Expect 235
comparisons. This is the base for #3.

### [#3](https://github.com/mithunramesh19/blood-multipart/pull/3) Verify hashes before timing extraction

`demo/benchmark` · `9d7f3e2`. Both commands reproduced the same SHA-256
before sending timed output to the null device. At 64 MiB the recorded
medians were 22.25 ms for Blood and 115.98 ms for Python. Blood peaked at
2,116 KiB RSS at both sizes. Fresh processes include Python imports.

Run `docker build -t upload-cli . && docker run --rm --network none upload-cli`.
Compare hashes with `docs/run.txt`. Next, keep Blood and Python alive
between requests to isolate startup costs.

### [#4](https://github.com/mithunramesh19/blood-multipart/pull/4) Replay a single browser upload

`demo/upload` · `e0dd70d`. Saving one request lets both parsers replay
identical bytes three times. The browser shows transfer speed separately.
A 128 MiB file can consume about 256 MiB of temporary space.

Run `docker compose up --build`, open [the upload page](http://127.0.0.1:3000/)
and run the 1 MiB example. Compare the two digests and replay medians.
Stop with `docker compose down`. Next, measure Blood writing directly to a
sink and check the stored digest.

## Find the cost of concurrency

### [#5](https://github.com/mithunramesh19/blood-multipart/pull/5) Reuse workers while resetting parser state

`perf/workers` · `a96ebe3`. A fresh parser per connection avoids carrying
an incomplete request into the next one. Counting payload bytes keeps disk
writes out of the clock but misses equal-length substitutions.

Run `blood build --release -o blood-multipart && python -m unittest test_workers`.
Both workers should reject truncation with HTTP 400 and accept the next
valid upload. Next, test whether a stalled sender can monopolize a Blood worker.

### [#6](https://github.com/mithunramesh19/blood-multipart/pull/6) Measure four workers under load

`perf/load` · `42b0a34`. At 100 clients and 4 KiB reads the recorded ratio
was 10.4× for a text batch and 2.4× for one binary file. Both delivered
1 MiB. Content and file count changed together, and the client shared CPU
with the workers.

Run `docker run --rm --network none upload-check python loadtest.py batch --chunk 4096`.
Check for 1,048,576 bytes per success. Next, vary only the number of files
fed to Blood while preserving the concatenated payload.

### [#7](https://github.com/mithunramesh19/blood-multipart/pull/7) Read throughput alongside tail latency

`demo/concurrency` · `d06eb35`. The browser coordinates a server-local test.
Throughput, p95 and memory share a client count. The heatmap retains the
recorded run while live measurements change. Only one experiment can run
at a time.

Run `docker compose up --build`, open [the dashboard](http://127.0.0.1:3000/load),
choose **Run test** and select **100**. Check that all three plots move
together. Stop with `docker compose down`. Next, drive the Blood pool from
another host to measure client contention.

### [#8](https://github.com/mithunramesh19/blood-multipart/pull/8) Hold payload bytes fixed across file counts

`perf/outliers` · `0fc08d9`. With 100 clients and 4 KiB reads, splitting
the same MiB from one file into 1,024 raised the ratio from 2.17× to 10.83×.
Python fell from 856 to 175 MiB/s. Blood stayed near 1,900 MiB/s. Extra
headers still increased wire size.

```sh
for profile in one batch; do
  docker run --rm --network none upload-check python loadtest.py "$profile" --chunk 4096
done
```

Next, investigate the nine Blood requests over 40 ms with one client,
one file and 64 KiB reads. Worker CPU alone cannot explain time spent waiting.

### [#9](https://github.com/mithunramesh19/blood-multipart/pull/9) Change the sender’s TCP behavior

`demo/tcp` · `83e030c`. Enabling TCP_NODELAY can send small packets sooner
at the cost of more packets. Blood recorded 29 and 11 waits of at least
40 ms in the two default runs and zero in both enabled runs. The p99
improvement varied on repeat.

Run `docker run --rm --network none upload-check python tcp_probe.py`.
Expect four summaries of 1,600 requests. Next, collect packet traces at
the Blood worker before attributing the stalls to delayed acknowledgments.

## Follow an upload through the framework

### [#10](https://github.com/mithunramesh19/blood-multipart/pull/10) Give the application ownership of I/O

`lib/multipart` · `f01c54c`. A Blood package with no host capabilities now
serves both CLI and worker. Returning offsets lets the consumer use slices
directly. It must retain unfinished bytes and finish using slices before
reusing the input buffer. The constructor rejects boundaries over 256 bytes.

Run `blood check && blood test && blood build app.main --release -o blood-multipart`.
Repeat the #2 example. Next, pause a Blood consumer mid-part and verify
that resumed writes preserve the digest.

### [#11](https://github.com/mithunramesh19/blood-multipart/pull/11) Fix the scoring rules before running FastAPI

`bench/protocol` · `b933ca1`. A 256 KiB file stays below Starlette’s 1 MiB
threshold. A 2 MiB file crosses it and also requires eight times the hashing.
The protocol checks the worker identity and digest, then uses wall time
for throughput so overlapping requests count once.

Run `python -m unittest framework.test_protocol`. Three tests cover independent
decoding, corrupted responses and scoring. Next, keep the Blood input
identical and vary only the spool threshold.

### [#12](https://github.com/mithunramesh19/blood-multipart/pull/12) Call Blood from Python in process

`feat/native` · `7ae97fe`. The shared library returns offsets and Python
dispatches callbacks. This removes subprocess pipes but requires a native
call per event and sometimes copies incomplete suffixes. All 235 checks
passed under the stricter completion rule.

Run `sh native/build.sh && python -m unittest native.test_native`. The eight
tests include cleanup after cancellation. Next, batch Blood events and
recheck callback order and cancellation before timing the change.

### [#13](https://github.com/mithunramesh19/blood-multipart/pull/13) Keep the FastAPI endpoint identical

`bench/fastapi` · `816d191`. Swap one private Starlette reference and keep
spooling, readback and hashing. At 100 clients the two throughput ratios
were 1.08× and 1.15× for 256 KiB, then 0.99× and 1.04× for 2 MiB. Blood
trailed in both small-file runs with one client.

```sh
docker compose -f framework/compose.yaml up --build --wait -d
for port in 8111 8112; do
  curl -fsS -F caption=Q4 -F file=@README.md "http://127.0.0.1:$port/upload"
done
docker compose -f framework/compose.yaml down
```

Compare matching hashes and distinct parser labels. Next, record actual
HTTP chunk sizes and Blood callback counts with one client.

### [#14](https://github.com/mithunramesh19/blood-multipart/pull/14) Verify eight formats at two sizes

`bench/formats` · `17d1e49`. Reopening 16 generated files checks their
validity. The faster parser changed in 26 of 64 settings when order reversed.
One fixture per size and format gives little evidence about typical files.
An upload digest also says nothing about extraction speed.

Run `python -m pip install -r formats/requirements.txt` and
`python -m unittest formats.test_fixtures`. Next, send several independent
files per format through Blood and repeat in reversed order.

### [#15](https://github.com/mithunramesh19/blood-multipart/pull/15) Change storage policy at fixed input size

`bench/stages` · `e593965`. Raising the per-file threshold from 1 to 4 MiB
lowered median time for every 2 MiB format and both parsers in both runs.
At the default threshold writes, rewind and endpoint work took 82–92% of
measured time. Parsing took 2–10%. Direct ASGI requests exclude sockets.

```sh
python -m pip install aiohttp==3.14.5 matplotlib==3.10.8
python -m unittest formats.test_trace.TraceTests.test_saved_trace_matches_http
```

This checks saved hashes, rollover and timing totals. Next, measure Blood
under simultaneous uploads with a memory limit before raising any default.
