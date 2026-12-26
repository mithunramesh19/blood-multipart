# Can a different text index speed up rebuilds?

![Build latency and top-three retrieval quality](databases.png)

The [snapshot experiment](POLICY.md) pays to rebuild every changed
collection. Before implementing another index, compare local alternatives
with the same 2,650 passages from [the two SQuAD volumes](HELDOUT.md).
These are the existing 96 test questions. This is a diagnostic on a
known cohort. A better setting discovered here needs fresh evaluation.

## Show me

Run as an unprivileged user on Linux x86-64 with Python 3.12. From the
repository root in a virtual environment run

```sh
python -m pip install -r search/requirements.txt -r search/db-requirements.txt
export QA_DIR="$(mktemp -d)"
sh search/squad.sh
sh ci/db.sh
python -m search.dbbench > /tmp/dbbench.jsonl
```

The [driver](dbbench.py) uses PostgreSQL 16.2 binaries bundled with
pgserver solely for this disposable benchmark. It creates a private
temporary directory under /tmp, starts a local Unix socket with TCP
disabled and stops the cluster on exit. No existing database is needed.

## What gets timed

1. Prepare identical 128-word passages with 32-word overlap and heading
   resets outside the timer. Neither multipart parser nor splitter is
   under test.
2. Start the clock before creating the index. SQLite 3.53.1 opens a
   private memory database, creates FTS5 and loads rows with executemany.
   An already connected PostgreSQL session creates a temporary table
   with stored English tsvectors, loads rows, builds a GIN index and
   runs ANALYZE. Stop at commit. PostgreSQL includes local socket
   transfer. Cluster startup and connection time are excluded.
3. Time 96 individual queries through retrieval of up to three passages.
   Both use OR over the same word extraction and break ties by source
   order. SQLite uses Porter unicode61 and BM25. PostgreSQL applies
   English stemming, stop words and cover-density ranking (ts_rank_cd).
   These choices change matching and ordering. The first query used
   a bitmap GIN scan in a separate EXPLAIN check. Other queries may
   use different plans.
4. Compare every stored passage and offset with [Ranking](ranking.py).
   Check SQLite ranks against the frozen [test run](test.jsonl). Require
   identical PostgreSQL results across both loading methods and all
   repetitions. A hit requires the correct volume and a complete annotated
   answer span. There is no reader inference.

## Observed costs and answer availability

[18 local builds](dbbench.jsonl) on shared x86-64 Linux. Six trials reverse
execution order on alternate passes. Query time is the median of six
per-trial medians. First retrieval combines each build and its first
query before taking the median. All times are milliseconds.

| Configuration | Build | First retrieval | Query | Top 1 | Top 3 |
|---|---:|---:|---:|---:|---:|
| SQLite FTS5 | 76.08 | 81.85 | 3.59 | 70/96 | 84/96 |
| PostgreSQL executemany | 474.28 | 487.11 | 3.01 | 35/96 | 52/96 |
| PostgreSQL COPY | 424.31 | 428.73 | 3.09 | 35/96 | 52/96 |

COPY reduced the median PostgreSQL build cost by about 11%. SQLite
still had the lowest rebuild cost. In the first three results SQLite
alone covered 34 questions and PostgreSQL alone covered two. The warm
query medians favor PostgreSQL here, with materially fewer useful hits.

Keep SQLite as the rebuild baseline. A fair next test holds the ranker
constant or reranks a larger PostgreSQL candidate set, then measures
recall against latency on new questions. Also rotate the middle arm
and measure concurrent readers and durable writes before making
deployment choices. No timing threshold gates CI.
