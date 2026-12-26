# Does splitting a file change the cost of an upload?

A folder upload can place many files in one HTTP request. FastAPI receives
all of them before the endpoint begins reading. [The earlier burst test](../formats/burst.jsonl)
sent separate requests. Here **each request always carries 2 MiB of file bytes**.
The same seeded data is divided into ordered files. Only the multipart headers
and boundaries add a small variable amount of wire overhead.

| One request | 1 MiB threshold | 4 MiB threshold |
|---|---|---|
| 1 × 2 MiB | One temporary file | In memory |
| 2 × 1 MiB | Both in memory | Both in memory |
| 8 × 256 KiB | All in memory | All in memory |

Starlette rolls over when a file **exceeds** the threshold. A request-level
byte limit and file-count limit would serve different purposes. With 100
simultaneous requests, the last two shapes could retain 200 MiB of file data
alone if all were buffered together. The client count does not guarantee that
all uploads reach the same stage at the same time.

## Read the top two rows first

![Burst results from both visits](../docs/batches.png)

For 100 clients sending one large file each, raising the threshold kept
those files in memory. The table shows first and reverse passes separately.

| Parser and threshold | Worker RSS growth, MiB | Throughput, MiB/s | p95, ms |
|---|---:|---:|---:|
| Python 1 MiB | 112.5 / 60.2 | 78.6 / 86.9 | 2510 / 2258 |
| Python 4 MiB | 122.2 / 105.4 | 141.6 / 256.2 | 1371 / 695 |
| Blood 1 MiB | 59.2 / 59.2 | 93.5 / 92.4 | 2096 / 2120 |
| Blood 4 MiB | 150.0 / 98.2 | 137.1 / 192.9 | 1419 / 995 |

In all four comparisons the higher threshold increased throughput and worker
memory growth while reducing p95. The magnitude varied widely.

**Check the controls before changing defaults.** With two or eight files,
both thresholds produce the same storage behavior. Even there, for two files
under Python at 1 MiB, throughput moved from 269 to 160 MiB/s between passes.
The shared machine, scheduling and client can affect these numbers. Neither a
fixed speedup nor a capacity limit follows. Keep the existing default.

## Method and limits

- [The route](app.py) returns the caption, parser label and ordered list of
  filenames, sizes, digests and observed rollover flags. The [client](run.py)
  validates every response. Starlette's private flag is version-sensitive.
- One Docker image supplies both parsers. A disposable HTTPX client process
  starts a fresh Uvicorn child per condition inside the running Python
  container on its own loopback port. The normal workers stay unchanged.
  Comparisons with the host-side client in earlier experiments are unsafe.
- After a verified warmup, measure ten sequential requests or one burst of
  100 concurrent requests. Serial p95 is the maximum of ten. Repeat in reverse
  order. Peak minus warm baseline uses only the child process RSS sampled at
  a target interval of 5 ms. Short peaks can be missed. Client memory and OS
  file cache are outside that measurement.
- The Docker host had no enforceable per-container cgroup limits. Test a
  fixed memory budget and sustained mixed-size arrivals before increasing
  the threshold or choosing a concurrency limit. This route hashes files
  without extracting or embedding their contents.

## Reproduce

Use the [FastAPI Docker setup](../framework/README.md) from the repository root
on Linux x86-64. Use CPython 3.12 for the host commands.

```sh
python3 -m venv /tmp/batch-env
. /tmp/batch-env/bin/activate
python -m pip install -r framework/requirements.txt matplotlib==3.10.8
docker compose -f framework/compose.yaml up -d --build --wait
docker compose -f framework/compose.yaml cp blood:/app/native/libmultipart.so native/libmultipart.so
for parser in python blood; do
  for limit in 1 4; do
    PARSER=$parser SPOOL_MIB=$limit python -m unittest batches.test_app
  done
done
python -m unittest batches.test_run batches.test_report
python -m batches.run > /tmp/batches.jsonl
python -m batches.report /tmp/batches.jsonl /tmp/batches.png
docker compose -f framework/compose.yaml down
```

Expect 48 fresh processes and 2,640 timed requests plus 48 warmups.
To inspect the [saved evidence](../results/batches.jsonl) without Docker, run
`python -m batches.report results/batches.jsonl /tmp/saved.png` with Matplotlib installed.
