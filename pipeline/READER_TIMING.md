# How soon does the reader return a decision?

![Publish once and reopen by snapshot ID](reader-timing.png)

A client has decoded documents and wants the first answer, then another
answer using just the snapshot ID. Only publication runs a splitter.
The query paths share SQLite FTS5 and the same CPU ONNX reader. This
is a local SDK comparison. Upload, multipart parsing, network, server
startup, teardown, model initialization and dataset preparation are outside
the clock. Do not attribute a warm-query difference to native splitting.

## Reproduce

Use the [same wheel, inputs and frozen control](READER_CASES.md) and
[policy definitions](READER_SELECTION.md). Run both blocks on the same
quiet machine. Keep the outputs separate because trial numbers repeat.

~~~sh
python -m unittest pipeline.test_reader_timing
python -m pipeline.reader_eval baseline.jsonl > quality.jsonl
python -m pipeline.reader_timing quality.jsonl > timings.jsonl 2> timings.log
python -m pipeline.reader_timing quality.jsonl --reverse > mirror.jsonl 2> mirror.log
wc -l quality.jsonl timings.jsonl mirror.jsonl
~~~

Expect 440 quality rows and 1,536 timing rows per block. Each case runs
every policy and splitter three times per block. Select the lowest
SHA-256 digests of UTF-8 `timing-v1:` plus case ID in each group. Use
16 answerable questions, eight impossible and eight removed controls.
Identify a case by group **and** ID because the controls repeat prompts.
The eight execution slots rotate to balance absolute positions. Reverse
the slot order in the second block to equalize which engine goes first
within each pair. Blocks run consecutively, so compare their results too.

| Phase | Included time |
|---|---|
| Cold store | Publish into an empty folder, reopen by ID, search, read, check citation if answered |
| Warm ID | Immediately reopen the same ID, search, read again, check citation if answered |

Each process loads and primes one reader. No OS cache flush is performed.
A warm query repeats the same question with a new SQLite connection.
The reader clock includes tokenization, inference and selection. Each
policy gets its own full inference. A failure to reproduce the recorded
hits, margin where used, or cited span stops the run. The label and
hash comparison happen after the clocks stop.

Calculate coverage and accuracy on unique cases. For latency report each
group and phase separately, including wrong answers and refusals. Compare
time to a correct citation only on cases both methods solve, and give
that denominator. Retain all raw trials, median, p95 and per-trial spread.
Six repeats of one question do not make six independent questions.
