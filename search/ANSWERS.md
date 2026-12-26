# Time to the first correct, cited answer

Follow [the frozen question protocol](HELDOUT.md) and build the
[Blood bridge](../native/README.md). Keep QA_DIR set. Use the framework
and search requirements, then run these commands at the repository root.

```sh
python -m pip install -r search/reader-requirements.txt
sh search/reader.sh
export RAYON_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -m unittest search.test_answer search.test_reader search.test_answer_report
python -m search.cite blood 571153422419e3140095557e
python -m search.answer > /tmp/answers.jsonl
python -m search.answer_report < /tmp/answers.jsonl
```

The [reader](reader.py) uses a pinned quantized
[DistilBERT SQuAD model](https://huggingface.co/Xenova/distilbert-base-cased-distilled-squad)
on one ONNX Runtime CPU thread. It returns the highest summed start/end
logit span across the three results, limited to 30 wordpieces. There is
no generative model, calibrated abstention or second try. The model was
trained for SQuAD. This is an extractive benchmark on the public dev set.

Each request feeds 1,614,890 multipart bytes in 64 KiB reads. Volume zero
is Markdown. Volume one is Markdown in a JSON text field. Each citation
identifies the volume, zero-based Unicode character offset and length in
the decoded text. The demo resolves the citation and prints the answer
and article. Saved measurements omit question and answer text.

The clock starts immediately before ingestion. Upload time includes
multipart closure, decoding and byte-equivalent text verification. Index
time includes a fresh SQLite FTS5 index over 2,650 passages and BM25
retrieval. Reader time includes inference and checking the verbatim span
against both the retrieved passage and the original decoded volume.
Gold scoring occurs after the timer. An invalid citation, missing prediction
or truncated upload fails the run. A valid citation with the wrong answer
is a miss and has no time to a correct answer. Miss latency is reported
separately. No network, model startup, persistent index or queue is timed.

One development question warms each parser. Each pass times the same 24
held-out questions. Pass two reverses both question and parser order.
The report requires 96 rows and identical predicted spans in both arms and
passes. Each success requires the exact annotated text at the right offset.
This strict check can reject a reasonable paraphrase or different mention.

## Parser-only comparison

These saved numbers used the original bridge. To reproduce that version,
use commit `820894f` in a separate worktree and run `sh native/build.sh`
there. Later commits replace the native ABI with batched events.

[Raw attempts](answers.jsonl) on shared x86-64 Linux and CPython 3.12.14.
Both parsers returned identical citations for every question. Fifteen
of 24 questions were exactly correct in both passes. Nine missed.

| Pass | Python success median | Blood success median | Blood faster on | All attempts Python / Blood |
| --- | ---: | ---: | ---: | ---: |
| Forward | 409.3 ms | 414.0 ms | 6/15 | 403.0 / 402.9 ms |
| Reverse | 399.8 ms | 381.2 ms | 9/15 | 401.2 / 381.6 ms |

The upload stage across all attempts fell from 4.57 to 3.36 ms and from
4.67 to 3.38 ms. Indexing and inference took hundreds of milliseconds.
Blood won 15 of 30 paired successes overall. This gives no consistent
end-to-end advantage from switching parsers alone. Test the costlier
stages independently while keeping predictions identical.

## What do two more passages buy?

Of the 24 timed questions, three misses lacked a labeled answer in the
top three. Six more had an available span but the reader chose incorrectly.
For a separate check, use the remaining 72 questions from the held-out
cohort. These were already used in retrieval scoring, and had no prior
reader timing. The [frozen comparison](cutoff.py) excludes the 24 upload
questions. It alternates one and three passages, using the same retrieved
list, reader and label checks. One development question warms both widths.
The clock covers reader inference and citation validation only. Exclude
upload, indexing, retrieval, model startup and gold scoring.

```sh
python -m unittest search.test_cutoff
python -m search.cutoff > /tmp/cutoff.jsonl
python -m search.cutoff --report < /tmp/cutoff.jsonl
```

[144 reader attempts](cutoff.jsonl) on shared Linux, CPython 3.12.14.
The report reconstructs the passages to check each citation and score.
Deleting a row or changing a citation outside the top results fails validation.

| Passages | Evidence present | Correct answer | Median reader time | Median on 39 shared successes |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 53/72 | 41/72 | 85.5 ms | 86.8 ms |
| 3 | 63/72 | 46/72 | 254.7 ms | 253.3 ms |

Reading three passages gained seven answers and lost two. Both missed 24.
An evidence hit only guarantees availability of a labeled span. For a
short preview, one passage limits inference cost. For a cited answer,
three produced more exact matches here. A future adaptive reader could
request more passages for uncertain answers. Calibrate the decision on
development data and test it on new questions before using it in a service.

[Next experiment — choose one or three passages using BM25 scores](ADAPTIVE.md).
