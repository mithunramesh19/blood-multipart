# Concurrent HTTP uploads

Each JSON file preserves all latency observations and three alternating trial
pairs at 1, 10, 50 and 100 clients. The suffix is the maximum recv size in bytes.
The tests ran on shared Linux x86-64 in Docker with a four-CPU quota, Python
3.13.18, python-multipart 0.0.37 and Blood 0.0.23 in release mode.

```sh
docker build --platform linux/amd64 -t blood-load .
docker run --rm --network none blood-load python loadtest.py binary --chunk 65536
docker run --rm --network none blood-load python loadtest.py fields --chunk 4096
docker run --rm --network none blood-load python loadtest.py batch --chunk 65536
```

Each pool starts four long-lived workers sharing one TCP listener. Each worker
accepts one request at a time. Both pools receive 24 warmup requests before
timing. They take turns on the same CPU budget. For each level, each round
runs the larger of 100 or three times the client count. A client sends a new
upload after each response until the queue drains. The concurrency setting
includes requests waiting for a worker. Each request uses a fresh loopback
connection and carries exactly 1 MiB of payload.

* **binary** sends one file with a false boundary every 64 KiB.
* **fields** sends 1,024 text fields, 1 KiB each.
* **batch** sends 1,024 text file parts, each 1 KiB with a filename and content type.

Before timing, both CLI parsers must reproduce the source SHA-256. Timed HTTP
workers count the payload and require the closing marker. Every response must
report success and exactly 1,048,576 bytes. Timing excludes hashing and storage.
These are deliberately limited HTTP adapters for the benchmark. Keep them
private. They do not implement a production server or the full FastAPI stack.

## Reading the measurements

* Throughput divides completed payload MiB by total wall seconds across rounds.
* Latency includes connect, queueing, upload, parsing and response through EOF.
  p95 uses nearest rank on the pooled observations at that load.
* RSS sums Linux smaps_rollup across four workers before, roughly every 10 ms
  during and after a trial. The chart uses the largest sum. Shared pages
  count more than once. Brief spikes can be missed. Driver, socket buffers and
  page cache are outside the measurement.

The pilot in copy-baseline.jsonl used socket writes and approached a full
client CPU core. Reproduce with --sender copy. The matrix uses sendfile from
one memory-backed file with independent offsets for both engines. The load
generator and workers still share the host. Compare driverCpuSeconds with
seconds to spot remaining sender limits. The two runs are exploratory and
do not isolate a causal effect of changing the sender.

The repeat directory contains fresh pools for the settings that first crossed
10×. Multiple trials and repeat runs show substantial scheduling variation.
Treat ratios as observations on these particular fixtures.
