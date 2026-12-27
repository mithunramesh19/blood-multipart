# Publish a collection once and query by ID

![Time to publish and time to reopen by ID](store.png)

[Measurements and reproduction](STORE_BENCH.md)

A document upload can be megabytes. Repeated questions need just a 64-character ID
and a question when processes share the same snapshot directory.

```python
from blood_ingest import SnapshotStore

store = SnapshotStore("./local-snapshots")
key = store.publish(["Paris is in France.", "Dublin is in Ireland."])
assert store.search(key, "Ireland", limit=1) == [(1, 0, "Dublin is in Ireland.")]

# A second process needs only the folder and ID.
with SnapshotStore("./local-snapshots").open(key) as index:
    print(index.search("France"))
```

```mermaid
flowchart LR
    D[Ordered documents] --> H[Content ID]
    H -->|missing| L[Lock and recheck]
    L -->|still missing| B[Blood or Python splitter]
    B --> F[SQLite FTS5 and ID metadata]
    F --> P[Sync and rename]
    P --> S[(Shared local directory)]
    Q[ID and question] --> V[Validate and open read only]
    S --> V
    V --> R[SQLite BM25 and cited passages]
```

Blood handles passage boundaries on first publication by default. Pass
`splitter="python"` for the reference. Both use SQLite's Porter tokenizer
over Unicode61 and return document numbers and character offsets from zero.
Querying a published ID skips hashing the corpus, splitting and indexing for
**both** engines. Any improvement on that path comes from reuse.

## Identity and recovery

- `ensure(docs, splitter="blood")` returns `(key, built_here)`. Like `publish`,
  a repeat still consumes and hashes every document. The digest covers
  `blood-ingest/fts5/2` followed by the splitter and each ordered UTF-8 document,
  each field prefixed by its byte count as eight big-endian bytes. Bump the
  version for changes to passage boundaries, tokenizer semantics or disk format.
  Republish old v1 collections to add metadata. Old files stay untouched.
- Writers use one persistent lock file per ID, stage on the same filesystem,
  sync the completed database, atomically rename it and sync the directory.
  A crash can leave a hidden staging directory. Remove abandoned staging
  directories only with writers stopped. There is no automated eviction.
- Supply a **trusted private Linux directory** with local flock and rename
  semantics. IDs provide no access control. The store checks lowercase hex,
  regular files, matching ID and version and the FTS query interface. Missing
  IDs raise `FileNotFoundError`. Malformed IDs, misnamed snapshots and stale
  metadata raise `ValueError`. Validation assumes trusted writers and does
  not authenticate the data or scan every database page.

Run `bash sdk/check.sh` for a wheel installation, contract tests and multipart
demo. Run `python -m unittest pipeline.test_cache` from the repository with
the wheel installed to exercise competing processes and an interrupted writer.

The design follows [Hugging Face Hub's per-file coordination](https://github.com/huggingface/huggingface_hub/blob/db026174ef7ee8e24ec513de1244f896993eada2/src/huggingface_hub/file_download.py#L1292)
and keeps the [SQLite FTS configuration](https://github.com/simonw/sqlite-utils/blob/ede1f8ff4d8b0c3de3559bebe92ee57c2d2bc564/sqlite_utils/db.py#L3825)
explicit. Neither library is required.
