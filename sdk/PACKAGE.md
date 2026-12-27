# blood-ingest

Turn decoded documents into ranked passages with zero-based document numbers
and character offsets. Blood finds passage boundaries on the first build.
SQLite FTS5 ranks passages. Reopening by ID skips splitting and indexing.

## Install from a wheel directory

Use CPython 3.12+ with SQLite FTS5 on Linux x86-64 compatible with the build
host. The native libraries ship in the wheel. The runtime needs no compiler,
model downloads or external database. The wheel has no manylinux or musl guarantee.

Ask the builder for a directory containing the blood-ingest 0.2.0 wheel and
python-multipart 0.0.37 wheel. With those two files in `./wheels` run

```sh
python -m venv .venv
.venv/bin/python -m pip install --no-index --find-links ./wheels blood-ingest==0.2.0
.venv/bin/python -m blood_ingest.examples.offline
```

The example searches for France and Italy, checks the cited passages and
deletes its temporary collection on exit.

## Keep a collection for later searches

```python
from blood_ingest import SnapshotStore

store = SnapshotStore("./private-snapshots")
key = store.publish(["Paris is in France.", "Rome is in Italy."])
print(store.search(key, "Italy", limit=1))
# [(1, 0, 'Rome is in Italy.')]
```

Save the ID with the application record. Another process can open the
same directory and search by ID. Repeating `publish` still hashes the input.
Use `ensure` for an ID and a Boolean indicating whether this call built it.
The ID depends on document order, text, splitter and format version.
Use a trusted local directory supporting file locks and atomic rename.
There is no automatic cleanup or access control. Unknown IDs raise
`FileNotFoundError`. Invalid IDs raise `ValueError`.

## Choose a component

| Import from blood_ingest | Use |
| --- | --- |
| `parser("blood")` | Construct a callback parser per multipart request. Check the completion event before accepting the upload. |
| `split(text)` | Iterate start and exclusive end offsets. Defaults are 128 words, 32 words of overlap and heading resets. |
| `Index(docs)` | Use as a context manager for one in-memory collection. Search returns the top three passages by default. |
| `SnapshotStore(folder)` | Publish once, search by ID or use `with store.open(key) as index` for repeated searches. |

Pass `splitter="python"` to Index or publish for the reference splitter.
For exact term lookup use `Index(docs, postings="blood")`. Its `lookup`
returns passage IDs into `index.rows`, separate from ranked results.
Persisted indexes retain only ranked search. Offsets count Unicode code
points from the start of the corresponding document.

## Ask a private Shelf reader for answers

The optional HTTP example sends two sample documents to a running trusted
Shelf service and checks each answer against its original text. The server
and its extractive model are deployed separately.

```sh
.venv/bin/python -m blood_ingest.examples.remote http://127.0.0.1:8080
```

Import `SnapshotClient` and `ServiceError` from `blood_ingest.client`.
Call `client.publish(docs)` with exactly two nonblank strings, then
`client.query(key, question)`. The result includes `answer`, `doc` and
`offset`. Check the span against the original before displaying it.
A matching span can still be a wrong answer. HTTP failures raise
`ServiceError` with a numeric `status`. No redirects or automatic retries
are performed. Protect the service and storage separately.

Read the installed change history with

```sh
.venv/bin/python -c 'from importlib.resources import files; print((files("blood_ingest") / "CHANGELOG.md").read_text())'
```
