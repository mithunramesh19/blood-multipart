# Offline Blood ingestion SDK

[Start with a wheel](PACKAGE.md) · [Version history](CHANGELOG.md)

![What ships in the wheel](package.png)

[Use the private HTTP client](../pipeline/SNAPSHOTS.md#run-the-sdk-client)

[Publish once and query by snapshot ID](STORE.md) · [Performance and design](STORE_BENCH.md)

![SDK build time and first search with exact lookup](wheel.png)

One Linux x86-64 wheel serves a Python process without a Blood compiler
at runtime. The only Python dependency is python-multipart 0.0.37.
The default index ranks with SQLite FTS5. It needs a CPython 3.12+
installation with FTS5 support and a host compatible with the native
build. The Linux tag makes no manylinux or musl portability promise.

## Build once and install elsewhere

Use the [native build setup](../native/README.md) and Python with pip.
From the repository root, build the wheel and collect the hashed dependency.
Network access is needed for build tools and the dependency download.

```sh
bash sdk/build.sh dist
python -m pip download --only-binary=:all: --no-deps --require-hashes -r parity/requirements.txt -d dist
python -m venv /tmp/ingest-demo
/tmp/ingest-demo/bin/python -m pip install --no-index --find-links dist blood-ingest==0.2.0
/tmp/ingest-demo/bin/python sdk/demo.py
/tmp/ingest-demo/bin/python sdk/bench.py
```

[The demo](demo.py) feeds a split delimiter through Blood, then locates
Paris by term and France by rank. To reproduce the clean-environment tests,
run `bash sdk/check.sh`. The script leaves the checkout, clears PYTHONPATH,
creates a fresh environment, installs the two wheels without an index and
checks the API and demo. Source-tree development uses `PYTHONPATH=sdk/src:.`
after building the three libraries.

## Choose one engine at a time

```python
from blood_ingest import Index, parser, split

texts = ["# Travel\nTrains arrive in Paris.", "Library books"]
print(list(split(texts[0], engine="blood")))
with Index(texts, splitter="blood", postings="blood") as index:
    print(index.lookup("books"))   # [1], zero-based passage IDs
    print(index.search("book"))    # [(1, 0, 'Library books')]
```

- `parser("blood")` returns a callback parser class. Use one instance per
  request. Both engines require consumers to check the final completion
  event before publication. See [adapter limits](../native/README.md).
- `split` returns character offset pairs. Defaults are 128 words, 32 words
  of overlap and heading resets. [Unsupported native configurations](../search/blood_split.py)
  fall back to Python.
- `Index` accepts decoded strings. Set `splitter="python"` for the Python
  baseline. Its default `postings=None` avoids an additional unranked index.
  To enable exact lookup select `postings="python"` or `"blood"` and
  independently select `encoder="python"` (default) or `"blood"`.
  `index.rows` materializes passage tuples in index order.
- `search` returns (document number, character offset, passage text).
  `ranker="sqlite"` is the default. Experimental `"python"` and `"blood"`
  rankers support only top three and reject multi-token phrases. Exact
  lookup never filters the ranked search.
- `index.save(path)` creates a **new** private SQLite file in a trusted
  directory. Let the owner stage and publish it atomically. Open with
  `with Index.open(path) as index` for read-only ranked search. Exact
  postings and custom rankers are not serialized.

## Where Blood helps

[24 installed-wheel timings](trials.jsonl) on shared Linux x86-64 with
CPython 3.12, six rounds in alternating order after warmup. The synthetic
[benchmark](bench.py) builds 512 passages from 256 short documents, runs
one FTS5 query and one exact lookup, then verifies all passages and both
answers against Python. Each column reports median milliseconds.

| Splitter | Exact postings | Build | Through first query and lookup |
| --- | --- | ---: | ---: |
| Python | Python | 51.043 | 51.303 |
| Python | Blood | 47.152 | 47.408 |
| Blood | Python | 30.449 | 30.686 |
| Blood | Blood | 29.350 | 29.605 |

The larger reduction came from replacing the passage splitter. The exact
postings engine accelerated a separate unranked structure. Python encoding
and SQLite ranking were fixed. These measurements exclude multipart parsing,
transport, persistence and reader inference. The repeated vocabulary does
not establish a general search advantage.

## Packaging decisions

Blood's [FFI guide](https://github.com/anomalyco/blood/blob/dev/docs/guide/ffi.md)
documents exported C symbols and cdylib generation. The Python interface
follows the package-local loading pattern in
[llama-cpp-python](https://github.com/abetlen/llama-cpp-python/blob/main/llama_cpp/_ctypes_extensions.py).
The wheel includes only the selected adapters, dependency-light helpers
and three shared libraries under blood_ingest. They use ctypes without
linking to the CPython extension ABI. Rebuild on the target Linux baseline
and test there before distribution. No package was published.

## Does it generalize?

Start with [the new article audit](../pipeline/UNSEEN.md), then compare
[installed rankings](NEW_WIKI.md) and [the cost of each stage](PROFILE_WIKI.md).
The [cluster experiment](../pipeline/STRESS.md) runs the installed wheel
with a private volume and two concurrent producers.

[Read the 192-question ranking and reader follow-up](../pipeline/ADDITIONAL.md).
