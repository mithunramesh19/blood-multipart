# Which native stage shortens a correct Gradio answer?

![Four crossed paths isolate the reduction in passage splitting time](gateway.png)

Each arm uploads both SQuAD volumes to Gradio's real file route. The driver
reads the returned files, requires exact names, order and bytes, then sends
the decoded file contents and the question to a separate HTTP worker.
The model never sees answer labels. After inference the worker verifies
the span against retrieved evidence. The driver checks that the same span
resolves in the uploaded text and scores it against the annotated volume,
character offset and verbatim answer.

```mermaid
flowchart LR
  A[Two Markdown files] --> B[Gradio upload]
  B --> C{Parser}
  C --> D[Python]
  C --> E[Blood]
  D --> F[Verify files and send HTTP]
  E --> F
  F --> G{Splitter}
  G --> H[Python]
  G --> I[Blood]
  H --> J[SQLite FTS5]
  I --> J
  J --> K[Top 3 to ONNX]
  K --> L[Verify source and answer]
```

## Reproduce

Run the [worker](WORKER.md) on loopback with the pinned model. Use a
second shell at the repository root with [Gradio's dedicated interpreter](../service/README.md#show-me),
the native multipart bridge and QA_DIR pointing at dev.json from
[the question set](../search/HELDOUT.md).

```sh
python -m unittest pipeline.test_gateway
python -m pipeline.gateway --worker http://127.0.0.1:8080 --smoke
python -m pipeline.gateway --worker http://127.0.0.1:8080 > /tmp/measured.jsonl
python -m pipeline.gateway --report < /tmp/measured.jsonl
python -m pipeline.gateway --report < pipeline/gateway.jsonl
```

The smoke check requires four exact answers on a single known success from
the prior cohort. Use it to verify the deployment. For timing, the full run
warms each arm on one development question then rotates the starting arm
over 24 known test questions, one per test article. Each arm runs once per
question. Every request reuploads 1,608,245 payload bytes at 64 KiB per ASGI
read and rebuilds 2,650 passages with heading resets and 32-word overlap.

## What the clock includes

The end-to-end timer runs from the upload call through the final gold check.
It includes file readback, cleanup, UTF-8 decoding, JSON, loopback HTTP,
splitting, SQLite indexing, retrieval and inference. The upload subclock
ends at Gradio's response. The split subclock includes passage slicing.
Stage medians do not add to the end-to-end median. Worker CPU and minor
faults are deltas from splitting through index cleanup. RSS is a shared
worker lifetime high-water mark. The driver uses a process-local Gradio
parser patch, so run it in isolation. No user-facing server is exposed.

## Measured tradeoff

[Recorded matrix](gateway.jsonl) on shared x86-64 Linux, CPython 3.12,
Gradio 5.49.1 and one resident ONNX reader. A single benchmark client
issued all requests sequentially. Each timing below is a median in ms.
Stage columns include all 24 questions. The last column includes only
the same 15 correct cited answers per arm. All four arms gave the same
source spans on the remaining nine misses, which have no successful time.

| Parser | Splitter | Upload | Split | Index | Query | Reader | Correct end-to-end |
|---|---|---:|---:|---:|---:|---:|---:|
| Python | Python | 13.34 | 130.65 | 74.77 | 3.86 | 229.65 | 498.06 |
| Python | Blood | 12.17 | 8.89 | 73.31 | 3.62 | 230.27 | 364.33 |
| Blood | Python | 11.27 | 127.24 | 80.99 | 3.97 | 227.15 | 516.34 |
| Blood | Blood | 11.99 | 9.01 | 73.51 | 3.88 | 228.40 | 352.28 |

Both Blood stages won 14/15 paired successes against both Python stages,
with median paired speedup 1.398×. Switching only the splitter won 13/15
with either parser. In the split subclock Blood won all 48 comparisons.
The [scanner](WORKER.md) avoids a Python object for every word at the cost
of a UTF-32 copy. SQLite writes and reader inference still dominate.

Changing only the parser won 7/15 with the Python splitter and 9/15 with
the Blood splitter. Those small differences on shared hardware provide
no reliable parser advantage for two documents. Timings include one local
HTTP hop to the worker. Gradio itself uses in-process ASGI. Each request
gets a fresh index, with no reuse, queue or persistent publication. This
known cohort tests regression, not generalization to new documents.

An early pilot failed the arm-order check because warm-up shifted the
rotation. A second pilot shared the worker with another client, introducing
queue time. The saved run starts its rotation after warm-up and runs alone.
