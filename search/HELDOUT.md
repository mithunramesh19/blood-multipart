# Retrieval protocol frozen before ranking

Use the [search environment](README.md) on Linux. Download the public
[SQuAD 1.1 development set](https://rajpurkar.github.io/SQuAD-explorer/)
(Rajpurkar et al., CC BY-SA 4.0) locally. Only IDs and measurements go in Git.

```sh
export QA_DIR="$(mktemp -d)"
sh search/squad.sh
python -m unittest search.test_heldout
```

[Selection and offsets](heldout.py) use the first four question IDs per
article by SHA-256 order. Even-numbered articles counting from zero supply
96 development questions. Odd articles supply 96 held-out questions.
The index contains all 48 articles in both cases. The two volumes each
hold 24 articles. Titles become Markdown headings. These questions are new
to this project. Public benchmark exposure during model training is possible.

Compare 128-word windows, 32-word overlap, resetting at article headings
and both changes. Heading resets keep adjacent articles apart. They do
not repeat titles or parse arbitrary Markdown. Score vector search, BM25
and equal-weight reciprocal rank fusion from #26. The first three results
can contain up to 384 words. Overlap repeats content, short sections use
fewer words and model token counts can differ.

Count a hit only when a passage from the right volume contains an entire
annotated answer at its labeled character offset. This tests answer
availability, not whether the passage explains it. Select by development
hits at rank three, then rank one, then fewer indexed passages, then
iteration order. Freeze that choice before reporting test scores.

For latency, use the first sampled question per held-out article (24),
with a fresh upload and index per question. Both parsers must deliver the
same texts, citations and answers. Start before the first 64 KiB wire read.
Stop on the first returned answer after complete validation. Count a
success only for an exact annotated answer and matching volume and start.
Report failures separately with no oracle retries. Reverse parser order
and report per-pass timings on matched successes. Model loading and HTTP
are outside the timer.

## Development decision

[Development ranks](dev.jsonl) select **BM25 with both overlap and heading
resets**. It placed an annotated answer in the first three passages for
84/96 questions and first for 70/96. Use this setting for the answer timer
even if a different configuration wins on the held-out questions.

## Held-out results

The [locked decision](https://github.com/mithunramesh19/blood-multipart/commit/4bfeccc)
preceded the [test run](test.jsonl). Each cell counts questions with a
complete annotated span at rank one / within three results out of 96.

| Split | Passages | BM25 | Vector | Fusion |
| --- | ---: | ---: | ---: | ---: |
| Fixed | 1984 | 63 / 79 | 36 / 61 | 52 / 76 |
| Overlap | 2645 | 70 / 81 | 44 / 63 | 59 / 77 |
| Heading | 2007 | 63 / 75 | 36 / 61 | 53 / 79 |
| Both | 2650 | 70 / 84 | 43 / 58 | 61 / 77 |

The combined BM25 setting recovered five more questions than the fixed
control at the cost of 666 extra passages. Heading resets alone lost
four. Vector retrieval lost three with the combined splitter. Rerun on
the target corpus before paying that cost. An answer span may be present
without enough surrounding text for the reader to choose correctly.

```sh
python -m search.ranking dev > /tmp/dev.jsonl
python -m search.ranking test > /tmp/test.jsonl
```

Check the two files with `python -m search.rank_report /tmp/dev.jsonl /tmp/test.jsonl`.
Expect 12 configurations per fold. Missing IDs, invalid ranks or an
unexpected winner invalidate the run.
