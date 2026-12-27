# Send the articles once, then ask by ID

![Only the ID and question travel on a repeat read](by-id.png)

[PR #63](https://github.com/mithunramesh19/blood-multipart/pull/63) avoided
rebuilding a shared SQLite index. Each question still sent both articles
to a worker that decoded and hashed them. The private Shelf service now
separates publication from queries. Like [Qdrant's collection-scoped
API](https://github.com/qdrant/qdrant/blob/59dc45d1027ff33546093a6448b28a53d719544b/openapi/openapi-points.ytt.yaml#L3-L18),
a read names its collection. Here that name identifies an immutable pair
of documents in a trusted directory on one Linux node.

```mermaid
sequenceDiagram
    participant C as Client with originals
    participant A as Worker A
    participant S as Shared snapshot directory
    participant B as Worker B
    C->>A: POST /snapshots with docs and splitter
    A->>S: On miss split and publish FTS5 index
    A-->>C: snapshot_id and built
    loop Each question
        C->>B: POST /query with snapshot_id and question
        B->>S: Open read-only and retrieve top three
        B->>B: Extract answer and verify span in passage
        B-->>C: Answer, document number and offset
        C->>C: Check span against original text
    end
```

**Where Blood helps.** Blood can split the text on a cold build. Python
is the control. An ID query runs neither splitter nor multipart parser.
Its savings come from reusing the published index and sending less data.
Count publication in the first answer. Measure later questions separately.

## Try it locally

From the repository root with Python 3.12 and Blood on PATH, run

```sh
python -m pip install -r search/reader-requirements.txt
export QA_DIR="$(mktemp -d)" PYTHONPATH=sdk/src
sh search/reader.sh
sh search/build_split.sh
python -m unittest pipeline.test_snapshots pipeline.test_shelf pipeline.test_worker
python -m pipeline.shelf --folder "$(mktemp -d)" --port 8080
```

From a second terminal run

```sh
url=http://127.0.0.1:8080
id=$(curl -fsS "$url/snapshots" --json '{"docs":["🧭 The capital of France is Paris.","Rome in Italy."],"splitter":"blood"}' |
  python -c 'import json,sys; print(json.load(sys.stdin)["snapshot_id"])')
curl -fsS "$url/query" --json "{\"snapshot_id\":\"$id\",\"question\":\"What is the capital of France?\"}"
```

Expect `Paris` in document 0 at offset 27. Offsets count Unicode code
points from zero. A matching span proves that the passage contains the
answer. A separate gold label is needed to establish correctness.

## HTTP contract and accounting

| POST | Exact JSON fields | Limit | Work inside snapshot_ms |
| --- | --- | --- | --- |
| /snapshots | docs, splitter | 8 MiB | Hash, validate existing index or build and publish |
| /query | snapshot_id, question | 16 KiB | Open and check the named index |
| /answer | docs, splitter, question | 8 MiB | Ensure then open for search |

A **warm /answer opens twice**. The SDK checks the existing snapshot,
closes it, then opens it for search. A warm /query opens once. Timings
include that difference as well as the skipped hash. Neither snapshot
clock includes upload, JSON decoding or request validation. The /answer
route prechecks question length before snapshot timing. Both routes also
check the reader window at inference. Client time includes both checks
on /answer. Query time
includes retrieval and closing the index. Reader time includes citation
validation. Peak RSS is the process high-water mark. Worker is the hostname
and instance changes at server startup. Publication returns snapshot_id and
built. Query returns snapshot_id, doc, offset and answer. The original
/answer contract keeps key and built. GET /ready still bypasses admission.

Use one decimal Content-Length and uncompressed UTF-8 application/json.
Send exactly two nonblank strings and splitter `python` or `blood`.
A question must be nonblank and fit 1,024 characters and 444 reader
tokens. The SDK accepts only 64 lowercase hexadecimal digits as an ID.

Malformed input returns 400, an unknown ID 404, invalid size 413,
unsupported media 415 and missing evidence 422. A damaged index or
reader failure returns 500 without exposing exception text. Invalid
questions on /answer are rejected before the service creates an index.
A valid question with no hits can still leave a published index.
One worker admits one
body before decoding it. A busy worker drains the request without parsing
and replies 429 with Retry-After of one second. This gate does not bound
socket count, tokenizer memory, disk usage or total resident memory.

Keep the service private. There is no authentication, tenant isolation
or eviction. An ID conveys identity only. Trust the directory and its
writers, retain originals on the client and verify the echoed ID and
citation. See [publication and failure behavior](CACHE.md).

## Run the SDK client

Start the private service as above, then use the installed SDK.

```python
from blood_ingest.client import SnapshotClient

client = SnapshotClient("http://127.0.0.1:8080")
docs = ["The capital of France is Paris.", "Dublin is in Ireland."]
key = client.publish(docs, splitter="blood")
hit = client.query(key, "What is the capital of France?")
assert docs[hit["doc"]].startswith(hit["answer"], hit["offset"])
print(key, hit["answer"])
```

The HTTP publish route takes two texts. The local store also accepts
other collection sizes. The client checks the returned ID and the shape
of the citation. It rejects oversized JSON requests before connecting
and raises `ServiceError` on non-200 responses. It performs no retries.

## Compare the two requests

With both [pinned datasets](UNSEEN.md), reader, Gradio and the installed
wheel, run `bash pipeline/local_ids.sh`. The script writes a new run
directory, replaces both readers, and gives the second pair only the
issued IDs and a path to the existing storage. The two producers each
target a dedicated replica with one request in flight.

The [driver](by_id.py) alternates ID lookups with a full resend against
the same warm index. Each comparison uses the same questions and checks
the same source coordinates as the reference. [Replay](id_report.py)
with `python -m pipeline.id_report < /path/to/by-id.jsonl`.
Publication is timed separately. Request bytes measure the worker JSON
body. Upload bytes measure the documents passed through the local Gradio
route. Neither count includes headers, framing or response bytes.
This protocol does not measure a first-ever answer from an empty store.
