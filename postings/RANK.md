# When does native BM25 pay for its own preparation?

![SQLite wins at 96 queries and Blood at 192](rank.png)

**Keep SQLite for one upload and one question.** Blood won all six
comparisons after serving 192 queries per snapshot and lost all six at
96 queries. These endpoints bracket a crossover for this workload. They
do not establish a universal query threshold.

## How Blood helps

The [previous filters](RARE.md) could drop evidence by treating a stem
and its source word differently. This [ranker](bm25.py) starts with the
same FTS5 index as the reference. It extracts term, row and frequency
from [fts5vocab instance](https://sqlite.org/fts5.html#the_fts5vocab_virtual_table_module)
and groups postings by term. The [Blood kernel](kernel/bm25.blood) walks
only the requested posting lists, accumulates BM25 scores in a flat
array and retains three rows in one scan. The Python control walks the
same postings and uses a stable sort of positive scores. Both include
Python tokenization calls into a separate SQLite table per query.
The timing difference includes the selection algorithm.

```mermaid
flowchart LR
    A[Same 2650 passages] --> B[SQLite FTS5]
    B --> C[SQLite rank]
    B --> D[Term frequencies and length penalties]
    D --> E[Python score and sort]
    D --> F[Blood score and top three]
    C --> G[Compare every hit in order]
    E --> G
    F --> G
```

## Which implementation decisions matter?

- [rank_bm25](https://github.com/dorianbrown/rank_bm25/blob/master/rank_bm25.py)
  defaults to k1 of 1.5 and an average-IDF floor. Those choices can change
  the ranking. Follow [SQLite's implementation](https://github.com/sqlite/sqlite/blob/master/ext/fts5/fts5_aux.c#L697-L787)
  with k1 of 1.2, b of 0.75 and a floor of 0.000001 for nonpositive IDF.
  SQLite negates the score for ascending order. Here larger positive
  scores win and ties keep ascending row ID.
- [bm25s](https://github.com/xhluca/bm25s) demonstrates preparing sparse
  scores ahead of time. We precompute per-term IDF and per-row length
  penalties, leaving frequency saturation and accumulation inside the
  measured query.
- This snapshot supports the lab's OR query over quoted words using
  porter unicode61. A word split into multiple tokens, such as two_words,
  would require phrase positions. The adapter rejects it. Rebuild after
  writes. It does not implement arbitrary FTS expressions or updates.

## Measurements

[Six trials](rank.jsonl) on shared Linux with the pinned Blood toolchain.
Each trial creates one shared SQLite index, then a snapshot with 16,292
terms and 222,476 postings. Median setup was 51.12 ms for SQLite plus
317.23 ms for the snapshot. Totals below are medians of each trial's
setup plus measured query durations. The first column is the median of
the six within-trial query medians. Units are milliseconds.

| Path | Query | Setup + first | Setup + 96 | Setup + 192 |
| --- | ---: | ---: | ---: | ---: |
| SQLite FTS5 | 2.714 | 55.62 | 380.09 | 634.12 |
| Python postings | 2.296 | 376.90 | 632.37 | 887.97 |
| Blood postings | 0.434 | 374.58 | 436.11 | 479.33 |

Each cycle uses the same 96 [frozen questions](../search/HELDOUT.md).
The second cycle measures reuse, with no answer cache. Engine order
rotates by question and trial. All 1,152 comparisons matched the SQLite
top three in document, character offset and passage text. All engines
found labeled evidence in the first hit for 70/96 questions and in the
first three for 84/96. This measures retrieval only. Upload, splitting,
reader inference and cleanup are excluded. Snapshot construction keeps
a second copy of passage text. Memory and concurrent update costs need
measurement before enabling this in a long-lived service.

## Reproduce

Use the [native toolchain](../native/README.md) and [frozen corpus](../search/HELDOUT.md)
from the repository root.

```sh
sh postings/build.sh
python -m unittest postings.test_bm25
python -m postings.rank_bench > /tmp/rank.jsonl
```

CI runs one complete two-cycle trial. It fails on a mismatched ranking
or changed evidence position. Speed does not gate correctness.
