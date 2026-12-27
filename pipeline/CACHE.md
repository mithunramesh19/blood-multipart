# Can the next worker reuse a completed index?

![Cold and warm first searches using a shared FTS5 snapshot](cache.png)

The [earlier snapshot policy](../search/POLICY.md) kept one collection
in a Python process. This experiment reopens a completed SQLite FTS5
snapshot from a fresh process. A cache miss builds with the chosen
splitter. A hit bypasses both splitting and insertion. It still pays
for encoding the supplied documents to UTF-8, computing their content
key, opening SQLite and searching.

## Publication and failure

```mermaid
flowchart LR
    A[Ordered documents and splitter] --> B[Versioned key]
    B --> C{Snapshot exists?}
    C -->|yes| R[Open read-only]
    C -->|no| L[Lock key and recheck]
    L -->|already built| R
    L -->|missing| S[Build in private staging directory]
    S --> F[Sync and rename]
    F --> R
```

The [cache](cache.py) borrows two principles from prior work on GitHub.
[DiskCache](https://github.com/grantjenks/python-diskcache/blob/17d309381f06554895dada348eda3465370568fd/diskcache/core.py#L417)
supports process-safe operations through SQLite.
[Hugging Face Hub](https://github.com/huggingface/huggingface_hub/blob/db026174ef7ee8e24ec513de1244f896993eada2/src/huggingface_hub/file_download.py#L1282)
uses file locks and publication from staging. Here the SDK already owns
the SQLite format. The wrapper only needs a Linux advisory lock per key
and atomic rename on the same filesystem.

Use a trusted private directory shared by workers on one node, with
working flock, rename and fsync semantics. Keep the lock files in place.
A killed build can leave a hidden staging directory for offline cleanup.
The next writer ignores it and builds in a different directory. Snapshot
files are immutable. There is no eviction or repair. Bump VERSION when
the SDK format, SQLite tokenizer or runtime, splitter or layout changes.
Hashing length-prefixed UTF-8 fields preserves order and document
boundaries. Different splitter choices deliberately have separate keys.
The key provides identity only, and does not authenticate files.

## Reproduce

Use Linux x86-64 and the SDK's Python 3.12 environment. For a source
checkout run the following from the repository root with the Blood tools
on PATH. In a wheel environment omit the PYTHONPATH export.

```sh
export PYTHONPATH=sdk/src
export QA_DIR="$(mktemp -d)"
sh search/squad.sh
sh search/build_split.sh
python -m unittest pipeline.test_cache
python -m pipeline.cache_bench > /tmp/cache.jsonl
```

Tests race eight opens across four processes, kill a writer between
staging and publication, and keep an existing reader alive during
document changes. The caller closes each returned Index.

## How Blood helps

[Six trials](cache.jsonl) alternated splitter order, each with a new
directory. Every cold build and warm lookup ran in a fresh Linux process.
The [clock](cache_bench.py) starts after loading the same two SQuAD volumes
and ends at the first top-three search. Outside the timer each process
compares every passage and all 96 ranked results with a clean Python
rebuild. This uses local disk and the OS page cache. Cold means missing
snapshot, without dropping filesystem caches. It excludes upload,
startup, inference and network traffic.

| Splitter | Snapshot | Median lookup ms | Through first search ms |
| --- | --- | ---: | ---: |
| Python | Missing | 182.86 | 187.96 |
| Blood | Missing | 121.26 | 125.98 |
| Python | Present | 2.65 | 7.30 |
| Blood | Present | 2.23 | 6.75 |

Both files were 3,960,832 bytes. The Blood splitter lowered the median
cold time by 33%. Warm runs call neither splitter. The warm difference
cannot be attributed to Blood. Measure persistent volume latency,
eviction and lock wait before relying on these numbers in a cluster.
