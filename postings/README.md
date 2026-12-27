# Is a native inverted index worth building?

![Time to build unranked postings before and after including tokenization](build.png)

After [the database comparison](../search/DATABASES.md) the database and
ranker were still changing together. Here we remove ranking. Every path
receives exactly the same integer pairs and must return every passage ID
containing a term, in order. A posting has no score or word position.

The Blood release build beat direct Python lists on all eight paired
builds. Its median paired speedup was **11.49×** for inversion and
**1.26×** for the sum of encoding and inversion. Python still converts
the words to integers. That step now dominates. Neither timing includes
the reader or the upload.

## How Blood helps

The [kernel](kernel/postings.blood) counts pairs by term and adds the
counts to locate the end of each list. Traversing the input backwards
fills one flat array of passage IDs in stable order. Each end becomes a
start. For example, pairs (A,0), (B,0), (A,2) become offsets 0,2,3 and
IDs 0,2,0. A lookup of A reads the slice from 0 up to 2. One native call
borrows the integer array. No Python integer unpacking or list appending
is needed in the fill loop.

The [driver](bench.py) encodes the same 2,650 passages as #38. It uses
128 words, 32-word overlap and heading resets, Unicode case folding and
Python regex word matches. Deduplicating within a passage leaves 229,798
pairs over 23,035 terms. Both Blood profiles use the same kernel.
SQLite stores a composite integer primary key in memory without a rowid.
Its timer includes opening the connection, table creation, insertion and
commit. The other engines allocate their output inside the timer.
Python lists grow on demand. Neither in-memory array representation
offers SQL transactions.

## Results

Medians of eight rotated trials per engine in [32 fresh processes](bench.jsonl)
on shared Linux x86-64, CPython 3.12 and Blood 0.0.23. Times in milliseconds.
Combined times and paired ratios use the original trial rows.

| Engine | Build wall | Build CPU | Encode + build | 96 unions | Peak RSS KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Python lists | 43.16 | 43.12 | 242.04 | 76.23 | 39,210 |
| Blood release | 3.40 | 3.41 | 190.70 | 37.96 | 41,024 |
| Blood size | 3.49 | 3.56 | 194.26 | 37.44 | 41,134 |
| SQLite B-tree | 286.88 | 286.48 | 492.81 | 245.38 | 40,748 |

RSS is the process high-water mark through the build, including corpus
setup and interpreter memory. The size profile reduced library size
from 71,128 to 54,872 bytes. Release won only two of eight head-to-head
builds against size. Keep both profiles as controls.

The union time includes Python set creation from all in-vocabulary terms
in 96 test questions. Each lookup uses its engine's own representation.
After timing, an independent pass over text verifies all posting lists
and candidate sets. These unranked unions cannot measure BM25 quality.
Keep the [retrieval worker](../pipeline/worker.py) on FTS5 until stemming,
frequency and position information, tie breaks and citation checks are
covered. Next measure dictionary construction and tokenization separately.

## Reproduce

Use the [native prerequisites](../native/README.md), then from the repository
root run the following. The smoke test checks all engines once, including
empty input, missing terms, Unicode and invalid pairs in unit tests.

```sh
export QA_DIR="$(mktemp -d)"
sh search/squad.sh
sh postings/check.sh
python -m postings.bench > /tmp/postings.jsonl
```
