# Can a cheaper word scanner reduce search latency?

[The burst experiment](BURSTS.md) found that four active requests could
delay validated search. [Stage timings](README.md#where-did-the-time-go)
pointed to the word scanner. The default splitter now asks the regex
engine to match up to 128 words together. The previous implementation
materializes a match for each word. Other widths keep the original code.

Use the [existing environment](README.md) and run from the repository root.

```sh
python -m unittest search.test_chunks search.test_paired
sh search/compare.sh > /tmp/scanners.jsonl
python -m search.paired_report < /tmp/scanners.jsonl
```

Each process checks all 2,304 spans, warms both scanners and alternates
their order across three pairs. The second pass reverses the visit order
and the starting scanner. Every timed request verifies both top passages
using the same model, parser choice and queue limits as the burst test.
Expect 72 bursts and 576 timed requests. Peak RSS covers both scanners in
each process, so it cannot compare their memory use.

A ratio above 1 means the new scanner finished the burst sooner.
Compute the old elapsed time divided by the new elapsed time within
each adjacent pair, then take the median of six ratios per setting.

## Paired results

[Raw observations](scanners.jsonl) on shared Linux, four CPU quota,
CPython 3.12.14. Latencies pool 48 requests per cell including queue time.

| Parser | Slots | Median speed ratio | Validated p50 ms old → new | Validated p95 ms old → new |
| --- | ---: | ---: | ---: | ---: |
| Python | 1 | 1.25× | 422 → 324 | 820 → 618 |
| Python | 2 | 1.44× | 425 → 294 | 810 → 527 |
| Python | 4 | 1.54× | 545 → 347 | 834 → 581 |
| Blood | 1 | 1.44× | 487 → 331 | 884 → 707 |
| Blood | 2 | 1.73× | 467 → 273 | 839 → 471 |
| Blood | 4 | 1.59× | 486 → 361 | 787 → 537 |

The new scanner won all 36 paired bursts. Two slots gave the lowest
validated p50 and p95 for each parser with the new scanner. Four slots
gave the earliest median private preview. The earlier four-slot p95
regression was less pronounced even for the old scanner on this run.
Compare adjacent trials before attributing a difference to a code change.
Use two slots as the next control for this fixture, then test with real
document distributions and memory budgets before changing service defaults.

The trials used integer width 128. A compatibility fix during the run
routes non-integer widths back to the original validation. It leaves
the measured scanner and integer-width output unchanged.
