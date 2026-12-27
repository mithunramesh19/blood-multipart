# Why use the ID on subsequent reads?

![Publishing a new collection is faster with Blood. ID lookups bypass the splitter.](store.png)

In [#63](../pipeline/CACHE.md), workers could share an index. A caller
still needed every original document to find it. The [store](STORE.md)
now returns a stable reference. Store this with the application record
that describes the collection. Pass it to another process sharing the
same trusted storage.

## What the SDK does

This project's Python package is **blood-ingest**. It binds a custom
[parser](../native/README.md), [passage scanner](../search/SPLITTER.md)
and optional [word index](../postings/ENCODING.md) compiled with the
upstream [Blood language](https://github.com/anomalyco/blood). The
package also manages publication, search and reopening. The default
ranker comes from SQLite FTS5. The Gradio, Kubernetes and ONNX examples
are clients of the SDK and have their own installations.

| Splitter | Publish missing index | Find by contents and search | Open by ID and search |
|---|---:|---:|---:|
| Python | 164.11 ms | 6.14 ms | 4.08 ms |
| Blood | 74.75 ms | 5.85 ms | 3.92 ms |

The [probe](store_bench.py) alternates splitter order across six fresh
directories on a shared Linux host. Each arm issues all 48 [questions](../pipeline/UNSEEN.md)
both ways in alternating order. The [raw file](store.jsonl) preserves
the 12 publications and 1,152 searches. Each read includes opening,
ranking, fetching and closing. The table uses medians of each trial's
medians. The two publish cells are medians of the publication clocks.
All ordered top-three tuples matched an independent Python split.

Blood won 5/6 publication pairs by scanning contiguous character buffers.
A warm ID skips both splitters. Repeating publish on identical content
encodes and hashes the input and validates the file, then search opens
the file again. The ID path opens it once. These results do not include
a multipart upload, network transport or answer extraction.

After [building and installing](README.md) and downloading the two
[verified datasets](../pipeline/UNSEEN.md), run from the checkout root

```sh
python -m sdk.store_bench > /tmp/store.jsonl
```

The live CI smoke compares every ID, passage and offset. Timings never
gate a merge. Keep IDs inside a trusted application until access control,
quota management and deletion semantics exist.
