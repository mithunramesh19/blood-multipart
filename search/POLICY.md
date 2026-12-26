# Reuse identical snapshots, rebuild on edits

![Median session time comparing both snapshot policies](policy.png)

[Refreshing changed volumes](REUSE.md) cost more than rebuilding with
the Blood splitter on a one-volume edit. The [follow-up](policy.py)
keeps one collection in memory. On full text equality it skips writes.
On any change it builds a replacement before closing the old database.
That preserves the old index if splitting fails but temporarily retains
two indexes. This is a single-owner experiment with fixed split settings.

## Replay one session

Use the [same corpus and build steps](REUSE.md), then run

```sh
python -m unittest search.test_policy
python -m search.policy > /tmp/policy.jsonl
```

Each session submits eight full snapshots in order. Start cold, repeat,
edit one volume, repeat, edit both, repeat, restore both, repeat.
All requests get newly decoded strings. Both policies keep the previous
index until its replacement is ready. Always rebuilding is the control.

Each interval starts before the update and ends after the first top-three
BM25 result, including disposal of any previous index. Outside the timer
we compare all passage rows and the first hit against a clean Python
rebuild. On the first trial, including CI, we also compare all 96 test
questions at every step. This uses known questions for consistency.
Network, decoding, multipart, model inference and final cleanup are excluded.

## Total measured milliseconds across eight updates

[192 requests](policy.jsonl) on shared Linux x86-64, CPython 3.12.14,
SQLite 3.53.1. Each cell gives the median of six session sums.
Ratios are medians of paired session ratios with alternating execution order.

| Splitter | Always rebuild | Skip unchanged | Paired speedup | Faster sessions |
|---|---:|---:|---:|---:|
| Python | 1275.80 | 607.76 | 2.07× | 6/6 |
| Blood | 655.84 | 360.97 | 1.77× | 6/6 |

The four repeats account for the improvement. Across the four cold or
changed steps alone, skipping unchanged inputs won 3/6 Python and 2/6
Blood comparisons. This sequence assumes half of requests repeat. Vary
that fraction, measure peak RSS during replacement and test ownership
boundaries before retaining a snapshot across requests.
