# When does a warm index help?

![Full rebuild and incremental refresh by splitter](reuse.png)

[#20](README.md) and #21 append vectors to an in-memory list.
The later [citation benchmark](SPLITTER.md) rebuilds a SQLite FTS5
BM25 index per request. That makes index construction visible in
answer latency. What happens if the same collection returns?

[Install the corpus](HELDOUT.md) and [build the Blood splitter](SPLITTER.md).
From the repository root run

```sh
sh search/build_split.sh
python -m unittest search.test_reuse
python -m search.reuse > /tmp/reuse.jsonl
```

Each trial takes two new, already decoded strings from the same 48
articles. Prefix the first zero, one or two volumes with a marker to
change offsets and suppress the first heading match. A rebuild uses [Ranking](ranking.py). A refresh starts
with an untimed original index, compares full texts by position, then
deletes and replaces all passages of changed volumes in one transaction.
Source-ordered row IDs keep BM25 ties stable. Both use 128 words with
32-word overlap and heading resets.

## First top-three result in milliseconds

Medians of six runs with reversed arm order on alternate trials.
[72 samples](reuse.jsonl) on shared x86-64 Linux with CPython 3.12.14
and SQLite 3.53.1. Lower times are better.

| Volumes changed | Python rebuild | Python refresh | Blood rebuild | Blood refresh |
|---|---:|---:|---:|---:|
| 0 of 2 | 217.54 | 5.26 | 87.71 | 5.23 |
| 1 of 2 | 210.32 | 124.82 | 73.58 | 95.33 |
| 2 of 2 | 216.92 | 348.89 | 89.92 | 229.78 |

`index_ms` includes splitting, slicing and SQLite construction or refresh
through commit. `hit_ms` adds retrieval of the same first test question.
Only the splitter varies by language. Network, multipart parsing,
decoding, reader inference, cleanup and validation are outside both timers.
All trials compare ordered passage text, offsets and first hits to a fresh
Python rebuild. The first trial also verifies the complete top three for
all 96 test questions against that rebuild. CI runs this trial for every
combination. These are equivalence checks on known questions.

Unchanged texts bypass the splitter. With one changed volume the faster
Blood splitter made a fresh rebuild cheaper here. Deleting from FTS5
requires finding an unindexed volume and updating postings. We have
not isolated those costs. Measure them separately across smaller edit
fractions before selecting a switching threshold.

The prototype retains the prior decoded texts and a private in-memory
database. It assumes one owner with stable volume ordering and fixed
splitter settings. It measures one refresh. Long-lived memory use, repeated
updates, concurrent readers, durable storage and tenant isolation remain open.
