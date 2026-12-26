# Search during multipart ingestion

Run from the repository root with Python 3.12 or newer.
`python -m unittest search.test_chunks` checks the [passage splitter](chunks.py).

After #17 decodes a complete part, split its text into nonoverlapping groups
of 128 whitespace-separated words. Character offsets let search return the
original passage even if the same sentence appears twice. This preserves
internal whitespace and skips blank text. A term crossing a passage boundary
can lose context. Word count does not bound bytes or model tokens.

## Local embeddings

Use a clean environment. Fetch the MIT-licensed
[Potion base 8M](https://huggingface.co/minishlab/potion-base-8M) weights once.
The script checks all three files against pinned SHA-256 digests.

```sh
python -m pip install -r framework/requirements.txt -r search/requirements.txt
export POTION_DIR="$(mktemp -d)"
sh search/model.sh
python -m unittest search.test_embeddings
```

Keep POTION_DIR set for subsequent runs. The same local Model2Vec encoder
produces unit-length 256-dimensional passage and query vectors. Their dot
product gives cosine similarity. These static embeddings are cheap to run on
CPU and can miss context. The small ranking check verifies wiring only.

## When can a query find the first document?

Build [the native bridge](../native/README.md) with Blood 0.0.23 and
Clang/LLD 19 on Linux x86-64. Keep the same environment and POTION_DIR
as above. Run from the root.

```sh
sh native/build.sh
for parser in python blood; do
    PARSER=$parser python -m unittest discover -s search
done
for order in forward reverse; do
    sh search/run.sh "$order" > "/tmp/$order.jsonl"
    python -m search.report < "/tmp/$order.jsonl"
done
```

Each pass starts eight processes, each with one warmup and five measured
requests. The second pass swaps the parser order. Expect 40 JSON lines per
pass. Each request starts with an empty in-memory index. The selected
multipart parser is the only intended difference. Both arms use Python
for downstream orchestration and the same model and NumPy implementation.

The synthetic fixture keeps #17's 256 KiB Markdown and 2 MiB JSON sizes.
Each 1 KiB block contains 128 words. A relevant passage ends each document
among numbered farming passages. The first query, “feline pets”, must
retrieve the last passage about cats and kittens by filename, offset and
text. The second query checks automotive maintenance in the JSON file.
The [index](index.py) scores every passage with exact cosine similarity.

All times start immediately before feeding 64 KiB chunks from memory.
Model loading and fixture generation are excluded. No simulated sleep,
HTTP, persistence, model service or concurrent clients are involved.

- **First part** ends at the parser callback before decoding.
- **Private hit** includes decoding, chunking, embedding, insertion and a
  verified top result across 256 passages after 327,680 of 2,359,463 bytes.
  A truncated second file invalidates this provisional result.
- **Validated hit** includes that first search, processing the second file,
  successful multipart completion and repeating the first query across
  2,304 passages. The final JSON query runs outside the timer. An incorrect
  result aborts the run. The index stays local to the request.

## Observed wall times

Shared AMD EPYC 9V74 Linux worker, CPython 3.12.14, Model2Vec 0.13.0
with model2vec-rs 0.6.1. Each cell shows median / nearest-rank p95 in
milliseconds over 20 timed requests per parser per pass.

| Pass | Parser | First part | Private hit | Validated hit |
| --- | --- | ---: | ---: | ---: |
| [Forward](forward.jsonl) | Python | 0.324 / 0.756 | 8.554 / 11.824 | 73.841 / 87.818 |
| Forward | Blood | 0.220 / 0.451 | 9.400 / 11.724 | 86.412 / 100.187 |
| [Reverse](reverse.jsonl) | Python | 0.374 / 0.641 | 8.511 / 10.383 | 78.110 / 95.334 |
| Reverse | Blood | 0.207 / 0.941 | 9.105 / 10.538 | 81.820 / 100.074 |

Blood reached the first part earlier by median in both passes. Python
returned the first private hit 0.6–0.85 ms sooner by median. Process-level
medians overlap. With four processes per parser per pass and repeated
synthetic text, these observations cannot establish a general speed ranking.
Most time elapsed after the first part. Profile embedding and index work
before optimizing the parser for this workload.

## Where did the time go?

Run `sh search/run.sh forward > /tmp/stages.jsonl`, then
`python -m search.report < /tmp/stages.jsonl`. The same report reads the
[40 saved requests](stages.jsonl). Median wall milliseconds per upload,
summing the two documents before taking each median, on shared Linux
with Python 3.12.14 and the pinned model.

| Parser | Chunk | Embed | Insert | Queries | Other | Validated |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Python | 48.41 | 16.75 | 0.0028 | 0.58 | 6.71 | 74.29 |
| Blood | 55.35 | 18.21 | 0.0029 | 0.64 | 5.62 | 79.31 |

Chunking includes slicing the strings. Embedding includes normalization
checks. Insertion only appends a tuple with the already built matrix.
Microsecond differences here are within timer overhead. Queries include
encoding and scanning twice for the first document. Other time includes
parsing, extraction, validation and orchestration. Medians need not add up.
Both parsers call identical downstream code. Differences there reflect
run variability. Chunking dominates this synthetic workload, making the
word scanner a better optimization candidate than the index append.

[Compare sequential and bounded concurrent uploads](BURSTS.md).

[Paired passage scanner optimization](SCANNERS.md).

[Check retrieval against repository documentation](QUALITY.md).

[Compare overlap and heading boundaries on held-out articles](HELDOUT.md).

[Time the first correct cited answer](ANSWERS.md).

[Cross both multipart parsers with both passage splitters](SPLITTER.md).
