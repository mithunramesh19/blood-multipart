# When is one passage enough?

![Correct citations and mean reader time by passage policy](adaptive.png)

[PR #32](ANSWERS.md#what-do-two-more-passages-buy) found that reading
three passages gained seven answers and lost two against reading one.
Can retrieval scores identify cases where we can skip two passages?

```mermaid
flowchart LR
  Q[Question] --> R[BM25 top three]
  R --> G{Relative lead above dev median?}
  G -->|Yes| A[Read passage 1]
  G -->|No| B[Read passages 1 to 3]
  A --> C[Verify cited span]
  B --> C
```

SQLite FTS5 returns negative BM25 scores. For a first score of −8 and
a second of −5 the relative lead is (−5 + 8) / 8 = 37.5%. We fixed the
threshold at the median lead on 96 development questions, without using
the answer labels. The goal was to cut the passage count by about a third.
An exact tie at the threshold keeps all three.

## Show me

Follow [reader setup](ANSWERS.md) including the bridge, SQuAD data and
pinned reader. From the repository root, replay the [saved attempts](adaptive.jsonl)
or rerun all 576 reader attempts on one ONNX thread.

```sh
sh native/build.sh
python -m unittest search.test_adaptive
python -m search.adaptive --report < search/adaptive.jsonl
python -m search.adaptive > /tmp/adaptive.jsonl
python -m search.adaptive --report < /tmp/adaptive.jsonl
```

The [trial](adaptive.py) takes positions 5–12 in the [frozen ID ordering](HELDOUT.md)
for each of the 24 test articles. These 192 questions are new to this
project. The articles and public benchmark are familiar. Each question
runs all three policies in rotating order after a development warmup.
All receive the same BM25 top three from the heading-aware index with
128-word windows and 32-word overlap. The trial requires three hits per
question. Sparse indexes with fewer hits need a separate fallback.

CI reconstructs retrieval, routing and gold scores. It requires the same
citation as the chosen fixed-width run and rejects missing or extra rows.
The timer includes extraction and citation validation. It excludes startup,
upload, parsing, indexing, retrieval, routing and gold scoring. Each arm
runs once per question on a shared Linux host. This isolates reader cost
and cannot establish an end-to-end Blood speedup.

## The average improved more than the median

The development median was 20.199%. On the test set the rule chose one
passage 78 times. It read 420 passages, down from 576 with three every time.

| Policy | Evidence | Exact citation | Mean ms | Median ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| One | 148/192 | 115/192 | 76.95 | 72.21 | 116.29 |
| Three | 168/192 | 124/192 | 227.34 | 215.75 | 294.46 |
| Adaptive | 166/192 | 127/192 | 164.36 | 189.33 | 275.18 |

The adaptive rule saved 27.7% of mean reader time against three, but a
majority still ran the expensive path. The median fell only 12.2%. On
the 105 shared successes, median times were 72.17, 217.27 and 126.57 ms
respectively. p95 uses the nearest rank across all attempts.

Adaptive gained five exact answers and lost two against three. A later
passage can distract the reader even when evidence is already available.
Seven changed outcomes are too few to claim an accuracy gain. Keep the
threshold fixed and repeat on fresh articles with the multipart upload,
index build and routing inside the clock before changing any default.
