# Does the ranking result survive a fresh question sequence?

![SQLite wins through 96 queries and Blood wins through 192](../sdk/reuse.png)

[PR #60](../postings/RANK.md) repeated the same 96 questions twice.
This test runs 192 distinct question texts once per index on the 48
[SQuADShifts articles](UNSEEN.md). We take positions 2–5 by the same
question-ID hash ordering. All 192 IDs differ from the earlier 48.
One text repeats a question from that earlier sample, so 191 texts are
new to this comparison. No question was dropped based on its outcome.

## Who should pay for the second index?

Use the [installed SDK](../sdk/README.md) to create a separate index per
ranker. All three paths include Blood passage splitting and Porter FTS5.
The two optional rankers add a posting snapshot. We rotate all six build
orders and rotate query order among engines for every question. The
[probe](../sdk/reuse_wiki.py) compares ordered document IDs, offsets and
passage strings every time. All 1,152 comparisons matched.

[Six trials](../sdk/reuse_wiki.jsonl) from shared x86-64 Linux running
CPython 3.12. Times in milliseconds. The query column reports the median
of the six trial medians. Each total is the median of build plus the sum
of query times up to that position. Excludes cleanup, uploads and inference.

| Ranker | Build | Query | First | Through 96 | Through 192 |
|---|---:|---:|---:|---:|---:|
| SQLite | 51.34 | 2.255 | 52.77 | 310.69 | 553.22 |
| Python postings | 278.73 | 1.908 | 281.09 | 501.85 | 706.83 |
| Blood postings | 278.94 | 0.495 | 279.51 | 357.33 | 409.92 |

Blood scores compact frequency arrays and keeps the best three hits.
SQLite won all six comparisons at 96, Blood all six at 192. Query order,
vocabulary and setup costs can move the crossover. Keep the low-setup
SQLite path by default. The persistent service currently reopens only
the SQLite file, so it would need long-lived ranker reuse to realize
the query gain.

## Can we skip inference on two passages?

![The adaptive reader reduces mean time with five changed outcomes](adaptive_new.png)

[PR #39](../search/ADAPTIVE.md) fixed a rule before this sample existed.
Compute the relative lead of the first two SQLite scores. Above the
median from the original 96 development questions (20.199%), read one
passage. Otherwise read three. Native ranking returns spans without
scores, so this routing experiment still uses SQLite scores. We verified
the same spans with Python splitting and with native splitting and ranking.

[576 reader attempts](adaptive_new.jsonl) in rotating order gave 107,
110 and 113 exact citations for one, three and adaptive reading. Mean
reader plus validation time fell from 232.04 ms for three to 147.03 ms
for adaptive. The rule narrowed 94/192 requests. It gained four exact
answers and lost one relative to three passages. Five changed outcomes
are weak evidence of any accuracy gain. Both policies missed the one
repeated question. Passage selection explains these savings. Do not
add the ranking and reader speedups together.

## Reproduce

With [reader setup](../search/ANSWERS.md), the installed SDK and both
datasets in QA_DIR, run from the repository root

```sh
bash pipeline/unseen.sh
python -m unittest pipeline.test_unseen
python -m sdk.reuse_wiki > /tmp/sdk-rank.jsonl
python -m pipeline.adaptive_new --report < pipeline/adaptive_new.jsonl
python -m pipeline.adaptive_new > /tmp/reader.jsonl
python -m pipeline.adaptive_new --report < /tmp/reader.jsonl
```

CI exercises all three installed rankers on the 192 IDs and recomputes
labels and routing from the recorded attempts. The full ONNX sweep is
a separate experiment. For a deployment decision, time first correct
citations with concurrent traffic, including queueing and index updates.
