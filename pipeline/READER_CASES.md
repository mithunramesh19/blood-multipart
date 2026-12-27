# Freeze questions before choosing a reader

![Frozen comparison between two splitters](reader-cases.png)

The [previous reader](https://github.com/mithunramesh19/blood-multipart/blob/f00ed29a86ae8d98d7140733dd34a565e0649ca1/search/reader.py)
is the fixed control. Its ONNX model, tokenizer, 30-token answer limit,
SQLite ranking and top three are unchanged. The full experiment uses
one question list for both Python and Blood. Use only the first and
sixth questions from each article for [development](READER_TRACE.md).

| Group | Cases | What the reader can see |
|---|---:|---|
| Answerable | 96 | Both existing SQuADShifts volumes. Take two unused questions per article. |
| Impossible | 48 | Only the corresponding human-labeled SQuAD 2.0 paragraph. |
| Removed | 76 | A paired stress test. Keep only the other volume when no accepted string remains after case-folding. |

An ID can change while the question repeats. Skip the first six
hash-ordered IDs per article. Reject IDs and normalized questions used
previously, then keep the first two eligible in their original order.
The 35th article needs ranks eight and nine. These are new questions on
familiar articles. The removed group reuses prompts by design. A paraphrase
might still answer one of those prompts. Report all three groups separately.

The [official SQuAD 2.0 development data](https://rajpurkar.github.io/SQuAD-explorer/)
contains 35 titles. The 13 lowest title hashes contribute two distinct
paragraphs, the rest one each. The no-answer annotation is local to each
original paragraph. The scoring unit is a question and its input context.

## Reproduce the control

Use the [pinned evaluation environment](UNSEEN.md) and a compatible
blood-ingest 0.2.0 wheel. Keep the output local. Run from this checkout.

~~~sh
bash pipeline/no_answer.sh
python -m unittest pipeline.test_reader_cases pipeline.test_unanswerable
python -m pipeline.reader_cases > ids.jsonl
root=$PWD
old=$(mktemp -d)
git archive f00ed29a86ae8d98d7140733dd34a565e0649ca1 | tar -x -C "$old"
(cd "$old" && PYTHONPATH="$root${PYTHONPATH:+:$PYTHONPATH}" python -m pipeline.reader_baseline) > baseline.jsonl
sha256sum ids.jsonl baseline.jsonl
~~~

The baseline script refuses a different reader source hash. It runs
the #75 Python splitter path, records the passage hashes and saves each
prediction before the experimental policy is evaluated. No timing
or quality claim follows from a frozen list alone.
