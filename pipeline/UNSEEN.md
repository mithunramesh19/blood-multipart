# Does the scanner win on different articles?

![New articles confirm the splitter advantage](unseen.png)

[The earlier experiment](GATEWAY.md) asked 24 questions from our existing
SQuAD benchmark. Here the same pipeline receives two new Markdown volumes
made from [SQuADShifts new Wikipedia](https://github.com/modestyachts/squadshifts-website/tree/077771091a3993f5310cabc98f24a41d067c36cf).
The [download](unseen.sh) pins the source revision and file digest. The
[audit](unseen.py) rejects shared article titles, full paragraphs or
question IDs with SQuAD dev after normalizing case and whitespace for
titles and paragraphs. We found zero overlaps across 48 titles and 1,581
distinct paragraphs. We cannot rule out pretraining exposure, paraphrases
or similar subject matter.

We select the question with the lowest SHA-256 of its ID per article,
without examining answers or predictions. All 48 are evaluation items.
We keep the same heading-aware 128-word splitter with 32-word overlap,
Porter FTS5, three passages and CPU reader. No settings were tuned here.
The [192 attempts](unseen.jsonl) include every miss, with IDs, source
character offsets and all component clocks. The [report](gateway.py)
rejects missing arms, changed predictions, bad citations and false labels.

## What helped

On shared x86-64 Linux and CPython 3.12 we rotated four configurations
per question, sequentially, with a resident HTTP worker and no warmup.
Times start before the verified Gradio upload and include an index rebuild.
Each arm produced **31/48** exact cited answers and the same 17 misses.
A wrong answer has no time to a correct result. The last column summarizes
only the same 31 successes. Stage medians include all 48 attempts.

| Parser | Splitter | Upload ms | Split ms | Reader ms | Correct end to end ms |
|---|---|---:|---:|---:|---:|
| Python | Python | 9.04 | 67.63 | 219.01 | 386.28 |
| Python | Blood | 9.45 | 5.97 | 212.57 | 306.21 |
| Blood | Python | 8.06 | 75.63 | 217.29 | 388.92 |
| Blood | Blood | 8.40 | 6.34 | 214.14 | 305.07 |

Switching just the scanner with Python parsing won 30/31 pairs. Blood
scans contiguous character buffers and emits passage boundaries, avoiding
Python word objects. Switching just the parser with Blood splitting won
15/31, with median paired speedup 1.000×. Combined Blood won 29/31 at
1.284× median paired speedup. Keep both parser options. On a reused
index the scanner may disappear from the request entirely.

## Replay

Follow [gateway setup](GATEWAY.md) for the Gradio and reader environment.
Run the worker in a separate terminal. From the repository root run

```sh
bash pipeline/unseen.sh
python -m unittest pipeline.test_unseen
python -m pipeline.unseen --report < pipeline/unseen.jsonl
# Start python -m pipeline.worker in the other terminal
python -m pipeline.unseen > /tmp/new.jsonl
python -m pipeline.unseen --report < /tmp/new.jsonl
```
