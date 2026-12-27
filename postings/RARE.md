# Which questions lose evidence when common terms stop admitting passages?

![Rare terms reduce time at the cost of three top-three hits](rare.png)

[The first candidate filter](CANDIDATES.md) admitted almost the entire
collection. This experiment lets rare terms choose the candidate passages.
**Keep direct FTS5 as the default.** The filter cut query time for both
implementations but lost three supported answers out of 96.

## Freeze a rule before scoring

Use only the text of 96 development questions to pick the widest term
frequency ceiling that admits a median of at most 5% of passages.
The same 2,650-passage index serves all questions. The development rule
uses no answer labels. A question with no rare match falls back to direct
FTS5 and counts as admitting the entire collection during calibration.

| Maximum passages per term | 26 | 53 | 132 | 265 | 530 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development median admitted | 26 | **63.5** | 255 | 378 | 572 |

The [driver](rare.py) therefore uses 53. Exact terms occurring in at most
53 passages contribute all their IDs to a union. Other terms still count
in BM25 scoring. The database retains every passage for corpus statistics.
The callback tests membership during ranking. It cannot guarantee a bound
on the number of rows SQLite visits.

## How Blood helps

Blood supplies dense lists through [the native posting kernel](README.md).
The query compares those lists with Python lists under the same rule.
The improvement over direct FTS5 mostly comes from candidate selection.
The timings cannot isolate a meaningful native advantage in query latency.
Both filtered strategies require building an extra index. The [first
experiment](CANDIDATES.md) measures that startup cost separately.

| Search path | Median query ms | 96 queries ms | Top 1 | Top 3 |
| --- | ---: | ---: | ---: | ---: |
| Direct FTS5 | 3.92 | 399.25 | 70 | 84 |
| Rare Python lists | 1.85 | 185.93 | 69 | 81 |
| Rare Blood lists | 1.82 | 179.20 | 69 | 81 |

[Six rotated passes](rare.jsonl) on shared x86-64 Linux, CPython 3.12.
Query medians pool all 576 samples per arm. The next column takes the
median of six totals. The clock includes candidate selection, lookup
and ranking. It excludes building the indexes, calibration, upload and
inference. The 96 test questions have appeared in earlier experiments.
The measured outcome is retrieval of an annotated source span.

The median admitted count fell to 49 with one fallback. Both posting
implementations returned identical ordered lists, but 35 differed from
direct FTS5. Three questions lost top-three evidence and none gained it.
For question 57268bf9dd62a815002e890b only “enforce” admitted passages.
Its seven exact matches excluded the original first-ranked evidence.
A fresh evaluation should test stemming before membership checks.

## Reproduce

Use the [candidate prerequisites](CANDIDATES.md#reproduce), then run

```sh
python -m unittest postings.test_candidates postings.test_rare
python -m postings.rare > /tmp/rare.jsonl
```

CI checks calibration, empty fallback and both posting implementations.
