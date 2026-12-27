# From uploaded documents to a cited answer

![Split time falls while reader time varies on the same model](reader.png)

A caller sends two decoded documents to one private HTTP worker. The worker
rebuilds its own temporary index on each request. Gold labels stay with the
caller. No document identifier or index survives the request. One resident
DistilBERT reader runs locally and the server processes requests serially.

```mermaid
flowchart LR
    D[Two documents] --> P[Python regex]
    D --> B[Blood native scanner]
    P --> S[128 words with 32 overlap]
    B --> S
    S --> I[SQLite FTS5]
    I --> T[BM25 top three]
    T --> R[ONNX reader]
    R --> V[Verify source span in hit and document]
```

## How Blood helps

The [Python splitter](../search/heldout.py) creates a word-span list for
each section. The [Blood scanner](../search/blood_split.py) scans UTF-32
input, returning character offsets for complete passages. That avoids
building Python objects per word while paying for a UTF-32 copy. Both
paths reset at headings and slice the original Python strings.

[24 saved attempts](reader.jsonl) used the first frozen test question
from every second test article, with a development warm-up and alternating
splitter order. The article and question set is already familiar. All
twelve pairs returned the same answer, document, character offset and
2,650 passage count. Blood won the split stage in all twelve. **Only
six of twelve answers matched a gold span** on each path. A valid citation
can point to the wrong answer.

| Splitter | Split and slice ms | FTS5 build ms | Query ms | Reader and citation ms | Process CPU ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Python | 130.26 | 78.55 | 5.28 | 222.78 | 440.61 |
| Blood | 8.53 | 73.83 | 4.51 | 265.50 | 357.64 |

These are independent medians across all twelve attempts per arm on a
shared Linux host. SQLite and ONNX run the same code for both splitters.
Timing variation there cannot establish a native advantage. The stage
clocks exclude HTTP, upload, JSON, input checks and closing the index.
Process CPU and minor fault deltas include closing it. Peak RSS in KiB
is the Linux process lifetime high-water mark, shared across requests.
It cannot identify which splitter uses less memory.

## Run the control and start the worker

Use CPython 3.12 and the [Blood toolchain](../native/README.md). From
the repository root with an isolated Python environment run

```sh
python -m pip install -r search/reader-requirements.txt
export QA_DIR="$(mktemp -d)"
sh search/reader.sh
sh search/squad.sh
sh search/build_split.sh
python -m unittest pipeline.test_worker
python -m pipeline.profile_reader > /tmp/reader.jsonl
python -m pipeline.worker
```

The worker needs the reader model, tokenizer and compiled splitter.
The corpus is only needed for the control. No embedding model is loaded.

```sh
curl -fsS http://127.0.0.1:8080/ready
curl -fsS http://127.0.0.1:8080/answer -H 'Content-Type: application/json' \
  -d '{"docs":["The capital of France is Paris.","Other cities include London."],"question":"What is the capital of France?","splitter":"blood"}'
```

Expect document 0, zero-based character offset 25 and answer Paris.
Use `--host 0.0.0.0` only inside an isolated test network. This is a
benchmark worker without authentication or persistent storage. It accepts
a single Content-Length with at most 8 MiB of JSON, rejects malformed
requests, and reports HTTP 422 if retrieval supplies no usable context.
There is no calibrated abstention threshold for irrelevant context.
