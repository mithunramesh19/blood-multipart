# Can more simultaneous uploads make search useful sooner?

Use the [model and native setup](README.md) from the repository root.
Run on Linux with both parser implementations installed.

```sh
sh search/burst.sh > /tmp/bursts.jsonl
python -m search.burst_report < /tmp/bursts.jsonl
python -m unittest search.test_burst
PARSER=blood python -m unittest search.test_burst
```

One burst has eight simultaneous arrivals, each with the same two files
as #20. A worker handles an entire upload, including both queries and the
final JSON check. Each request has its own parser, event loop and index.
Threads share one warmed model and immutable input. Only one task per
available slot is submitted. A failure aborts the burst. The input body
already exists in memory, so the bound applies to active jobs. An HTTP
server would also need to limit accepted bytes and queued requests.

A fresh process per setting warms up once, then creates a new thread pool
for each of three bursts. Reverse the order for the second pass. Expect
36 rows and 288 timed requests. The sequential arm uses the same pool
with one slot. OpenBLAS and Rayon are set to one thread each.

- Throughput includes thread startup, event loop teardown and final JSON
  verification. It excludes pool shutdown, model loading and fixture creation.
- Private and validated times start at burst arrival, including queue delay.
  The private hit can be invalidated by the trailing document. Validated
  latency ends on the repeated Markdown query before the JSON check.
- Peak process RSS includes imports, model setup and earlier bursts in
  that process. It cannot establish a per-request memory limit.

## Results

[Raw runs](bursts.jsonl) on shared Linux, four CPU quota, CPython 3.12.14.
Each rate is the median of three bursts. Latencies pool 48 requests per
setting. The last column is the higher of the two process peaks.

| Parser | Slots | Uploads/s forward / reverse | Private p50 ms | Validated p50 / p95 ms | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Python | 1 | 10.12 / 9.18 | 375 | 459 / 862 | 167 |
| Python | 2 | 12.13 / 6.91 | 374 | 513 / 1154 | 169 |
| Python | 4 | 14.32 / 6.02 | 259 | 592 / 1327 | 189 |
| Blood | 1 | 9.16 / 9.50 | 361 | 468 / 866 | 167 |
| Blood | 2 | 10.51 / 7.42 | 367 | 550 / 1051 | 166 |
| Blood | 4 | 11.53 / 11.82 | 258 | 569 / 1409 | 190 |

Four slots shortened median time to a provisional preview but worsened
validated p95 and raised peak memory for both parsers. Python throughput
reversed direction between passes. Blood throughput rose in both passes.
Keep one slot for this latency baseline. A preview service and an agent
that requires a complete validated batch have different success criteria.
The next test should change only the expensive passage scanner and verify
identical offsets, rankings and workload before accepting a speedup.
