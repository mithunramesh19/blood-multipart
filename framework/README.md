# Does a native parser help FastAPI uploads?

Both containers run [the same endpoint](app.py). An HTTP client posts a caption
and one binary file. The response contains the filename, caption, byte count,
SHA-256 and parser label. A different parser is the only application setting
that changes.

![FastAPI comparison with eight rounds per setting](../docs/fastapi.png)

## Measured results

Each pair is **Python / Blood**. The first three columns of measurements give
medians across eight rounds. The last two give Blood throughput divided by
Python throughput using each run's four-round medians. Above 1× favors Blood.
A median of eight values need not equal the average of two medians.

| File | Clients | MiB/s ↑ | p95 ms ↓ | Peak RSS MiB ↓ | Run 1 | Run 2 |
|---|---:|---:|---:|---:|---:|---:|
| 256 KiB | 1 | 66.9 / 56.6 | 5.8 / 7.5 | 49.1 / 50.4 | 0.79× | 0.97× |
| 256 KiB | 10 | 86.5 / 89.6 | 57.5 / 49.8 | 56.1 / 57.6 | 1.97× | 0.91× |
| 256 KiB | 50 | 77.9 / 83.4 | 235.5 / 201.8 | 77.1 / 75.3 | 1.35× | 0.94× |
| 256 KiB | 100 | 60.5 / 72.6 | 353.4 / 271.7 | 87.4 / 85.8 | 1.08× | 1.15× |
| 2 MiB | 1 | 78.3 / 80.1 | 33.9 / 34.2 | 84.4 / 70.6 | 0.79× | 1.08× |
| 2 MiB | 10 | 91.0 / 99.5 | 274.7 / 260.8 | 87.6 / 78.6 | 1.09× | 1.14× |
| 2 MiB | 50 | 93.5 / 103.1 | 1251.2 / 1203.9 | 138.1 / 123.8 | 1.03× | 0.97× |
| 2 MiB | 100 | 81.6 / 83.1 | 2377.7 / 2355.6 | 172.6 / 171.1 | 0.99× | 1.04× |

- With 100 clients uploading 256 KiB each, Blood delivered 1.08× and 1.15× the Python throughput in successive runs. Median p95 fell from 353 to 272 ms across eight rounds.
- At 100 clients with 2 MiB files, the ratios were 0.99× and 1.04×. Both paths took about 2.4 seconds at p95. Sampled peak memory was similar.
- Small files with one client were slower with Blood in both runs. At 10 clients a 1.97× result reversed to 0.91×. A single run would have overstated the benefit.

All 12,800 timed responses passed validation. These measurements cannot tell
us whether the parser, storage, client or server scheduling caused a change.
The machine also hosted development work, including plotting the first run
during the repeat. Profile those costs independently before optimizing.
For Experiment C, compare the change in upload time with the change in time
to the first searchable document after each new processing stage.

## Reproduce

Run from the repository root on a Linux x86-64 Docker host with a local
daemon, readable worker processes in /proc, Docker 25+, modern Compose v2
and CPython 3.12. Allow disk space for the compiler and temporary uploads.
The image build tests both configurations in separate processes.

```sh
python3 -m venv /tmp/blood-client
. /tmp/blood-client/bin/activate
python -m pip install aiohttp==3.14.5 matplotlib==3.10.8
docker compose -f framework/compose.yaml up --build --wait -d
python -m framework.run > /tmp/fastapi.jsonl
python -m framework.chart /tmp/fastapi.png /tmp/fastapi.jsonl
docker compose -f framework/compose.yaml down
```

Expect 11 protocol and native tests, eight app tests per server and 64 timed
batches. The last JSON line must contain `"complete": true`. Any failed request
aborts the run. The chart requires all 64 batches. Replot both saved runs with
`python -m framework.chart /tmp/saved.png results/fastapi*.jsonl`.

For a manual comparison while the servers are up, send the same local file twice.

```sh
for port in 8111 8112; do
  curl -fsS -F caption=Q4 -F file=@README.md "http://127.0.0.1:$port/upload"
  echo
done
```

Expect identical file information and different parser labels. Use synthetic
files. These loopback services are for benchmarking and have no authentication
or total upload quota.

## What stays the same

- Starlette extracts fields and spools each file. The endpoint reads it back
  in 64 KiB chunks and hashes it. This includes work outside parsing and
  excludes browsers, internet transit, persistent storage and AI processing.
- [Starlette's form reader](https://github.com/Kludex/starlette/blob/1.11.2/starlette/formparsers.py)
  has no public selector for this low-level parser. One isolated process
  replaces the reader's module reference at startup. The other uses the
  unmodified Python dependency. Revert by restarting with `PARSER=python`.
  This private hook requires the pinned versions. The [tests](test_app.py)
  observe the constructor used on a real request and check rollover and cleanup.
- A deliberately incomplete extra part after both required fields returns
  HTTP 200 with python-multipart and 400 with Blood. The native parser insists
  on a closing delimiter. This known difference excludes a drop-in claim.
  See [the native limitations](../native/README.md).

## How to read the chart

Follow the [protocol](PROTOCOL.md). Each size starts with five warmups per
worker. Each timed batch starts with a fresh connection pool. Latency includes
connection setup when needed. Throughput includes validation by the host client.
The server's RSS is sampled from Linux statm roughly every 5 ms, including
interpreter and retained allocations. Memory carries over between batches,
and short peaks can be missed. RSS excludes the client and filesystem cache.

The [first run](../results/fastapi.jsonl) and [repeat](../results/fastapi-repeat.jsonl) used rootless Docker on a shared
Linux host, CPython 3.13.18 in the image, Blood 0.0.23 and [pinned packages](requirements.txt).
Both workers and the load generator shared the machine. There were no enforced
per-container CPU or memory caps. The saved chart combines two runs separated by a worker restart. It shows the median and range of eight
rounds per setting. The lines are descriptive, with no confidence interval implied. Test other hosts before extrapolating.
