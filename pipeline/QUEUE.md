# Should a producer send two requests to a one-slot reader?

![Local burst and queued latency and correct citations per second](queue.png)

[The concurrent run](STRESS.md) sent a pair of completed Gradio uploads
together to one reader. Busy responses sleep one second before retrying.
This comparison keeps the same reader, SDK, questions and clocks. Only
the release of the two HTTP requests changes.

```mermaid
flowchart LR
    A[Start timer A] --> B[Gradio upload A]
    B --> C[Start timer B]
    C --> D[Gradio upload B]
    D --> E{Release policy}
    E -->|Burst| F[Send both and honor HTTP 429]
    E -->|Queued| G[Send A then B]
    F --> H[Check both citations]
    G --> H
```

The queue has at most one waiting request per producer. Both original
start times precede their own Gradio upload. In queued mode B waits for
A's answer and citation check. A's total includes the upload of B in
both modes. `queue_ms` is the interval from both uploads being ready to
starting the individual HTTP send. It includes event-loop scheduling
in burst mode. It is already part of `total_ms`. The producer still holds
both decoded payloads in memory.

## What changed?

Both schedules yielded 31 exact citations per engine out of 48 questions
before and after restart. Every answer, volume and source offset matched
the frozen baseline, including misses. Each row pools both engines and
both producers for 96 completed requests. Wait is the median queue delay
of the second request in a pair. p95 covers all requests, including
upload, queueing, retries and citation checks.

| Phase | Schedule | Retries | Wait ms | p95 ms | Window s | Requests/s | Exact/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| cold | [burst](queued-control.jsonl) | 48 | 6.88 | 1419.90 | 32.03 | 3.00 | 1.94 |
| cold | [queued](queued-single.jsonl) | 0 | 317.91 | 863.06 | 16.36 | 5.87 | 3.79 |
| restarted | [burst](queued-control.jsonl) | 48 | 8.10 | 1501.59 | 33.88 | 2.83 | 1.83 |
| restarted | [queued](queued-single.jsonl) | 0 | 278.21 | 708.00 | 13.93 | 6.89 | 4.45 |

## How Blood helps

Blood parses each upload and splits on a snapshot miss. With queued
delivery it won 13 of 31 paired successful comparisons in the first
phase and 17 of 31 after restart. The paired median Python/Blood time
ratios were 0.959 and 1.026. Neither establishes a repeatable native
speedup. Both engines benefited from replacing the one-second retry
with a wait for the previous request to finish. This schedule is a
useful control for a producer with exclusive access to one reader.
It cannot coordinate competing producers.

## Why schedule here?

[HTTPX connection limits](https://github.com/encode/httpx/blob/e347fb5e93b91f7cf63a575f595f33db8d90fe20/httpx/_config.py#L165)
and [aiohttp per-host limits](https://github.com/aio-libs/aiohttp/blob/8d67a9e4d5ab98ebb55a20f231537bf35a8fd6e4/aiohttp/connector.py#L344)
provide related controls. Our two-request batches already have one
dedicated reader per producer. Waiting for the first send to finish
also includes retries and citation checks and requires no new dependency.
The original retry logic remains active for external contention.

## Reproduce

Follow the [local prerequisites](STRESS.md#run-and-challenge-it). Build
the checkout bridge as well as installing the SDK because the Gradio
harness imports it before swapping parser classes. Use two allowed CPU
IDs on a Linux host. All four processes inherit the same affinity mask.

```sh
sh native/build.sh
bash pipeline/unseen.sh
python -m unittest pipeline.test_queue pipeline.test_stress_report
PORT=19440 taskset -c 0,1 bash pipeline/local_stress.sh burst
PORT=19440 taskset -c 0,1 bash pipeline/local_stress.sh queued
python -m pipeline.stress --report < pipeline/queued-control.jsonl
python -m pipeline.stress --report < pipeline/queued-single.jsonl
```

The [driver](stress.py) defaults to burst. Each command starts fresh
processes on two local ports, saves snapshots in a new directory and
restarts both readers once against that directory. The restart is outside
the answer clocks. This is one local run per policy in fixed order on a
shared machine. CPU affinity does not reserve cores. The producer arrival
rate is closed-loop because both requests must finish before the next
pair. This run cannot establish sustainable capacity under independent
arrivals, shared readers or a distributed scheduler.

Compute aggregate rates and nearest-rank tails across both producers
from each phase. The window runs from the earliest upload start to
the last citation check. Each completed question counts once even
if it needed another HTTP attempt.

```python
import json
from math import ceil
from pathlib import Path

for path in sorted(Path("pipeline").glob("queued-*.jsonl")):
    rows = list(map(json.loads, path.read_text().splitlines()))
    for phase in ("cold", "restarted"):
        batch = [r for r in rows if r["phase"] == phase]
        start = min(r["started_ns"] for r in batch)
        end = max(r["started_ns"] + round(1e6 * r["total_ms"]) for r in batch)
        seconds = (end - start) / 1e9
        times = sorted(r["total_ms"] for r in batch)
        print(path, phase, seconds, len(batch) / seconds,
              sum(r["correct"] for r in batch) / seconds,
              times[ceil(.95 * len(times)) - 1], sum(r["retries"] for r in batch))
```

## The Kubernetes comparison

Run `bash lab/check.sh answers` with the [cluster prerequisites](CLUSTER.md).
[The harness](stress.sh) runs burst first, then queued, on the same kind node.
For each policy it uses two 1-CPU readers with **384 MiB each** and two
1-CPU producers with 768 MiB each. Each policy gets its own snapshot
directory, distinct Job names and fresh readers. Each Job is followed
by pod identity and restart-count checks. The stress artifact holds the
burst rows. The queued artifact holds queued rows and memory.jsonl.

The chart above measures the two-CPU local control. For cluster results,
compare the artifacts from a single run. Inspect memory.max for the
402,653,184-byte cap, memory.events for reclaim and OOM counts and
memory.peak where exposed. These counters cover the whole reader cgroup,
including file pages and the short sampling process. Reader RSS and the
cgroup counter measure different things. A successful run establishes
fit for this workload. It cannot establish the minimum required memory.
The fixed schedule order may favor later runs with warmer caches.
