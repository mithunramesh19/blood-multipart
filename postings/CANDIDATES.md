# Does a fast native index improve BM25?

![Direct FTS5 beats both exact posting filters](candidates.png)

**Keep the worker on direct FTS5.** Building [Blood postings](README.md)
was fast. Adding them to a fresh BM25 index made these searches slower.
The median union retained 2,645.5 of 2,650 passages across 96 questions.
Common words match nearly everything.

```mermaid
flowchart LR
  Q[Question] --> O[Union all exact term postings]
  O --> F[Candidate membership check]
  Q --> M[Porter FTS5 match]
  M --> F
  F --> S[BM25 top three]
  M --> B[Unfiltered top three]
  S --> C[Compare full ordered passages and source offsets]
  B --> C
```

## How Blood helps

The optional [experiment](candidates.py) builds a second index with the
same two [source volumes](../search/HELDOUT.md). It compares Python lists
and the release Blood kernel. Every arm uses the worker's FTS5 schema,
128-word passages with heading resets and 32-word overlap, and a stable
row ID tie break. Python assembles a set of permitted passage IDs before
each filtered query. A SQLite callback checks the set during retrieval.
The full index remains intact so inverse document frequencies do not
change. SQLite may still visit all matching rows. This tests the cost
of filtering through Python, without changing the default worker.

| Path | Extra build ms | Median query ms | 96 queries ms | Top 1 | Top 3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| FTS5 only | 0 | 4.47 | 431.39 | 70 | 84 |
| Python postings + FTS5 | 48.90 | 7.54 | 716.12 | 70 | 84 |
| Blood postings + FTS5 | 2.65 | 6.17 | 582.94 | 70 | 84 |

Both filtered arms also cost a median 208.14 ms for shared Python token
encoding. The table excludes that cost and the common passage splitting
and FTS5 build. [Six passes](candidates.jsonl) alternate posting build
order and rotate the three query arms on shared Linux x86-64. Build and
96-query columns are medians across passes. The individual query column
pools all 576 observations per arm. It includes union construction,
function registration, retrieval, materializing the top three and removing
the callback. No upload, model inference or citation generation is timed.

Both filtered arms reproduced all 96 ordered top-three lists on every
pass. Evidence counts use the saved annotation spans. Exact matching and
Porter stemming differ. The negative test indexes “Running” then searches
for “run”. The prefilter loses a valid result. A future experiment should
vary term frequency cutoffs and count lost answers on fresh data before
using candidate filtering in a live request.

## Reproduce

Follow [setup](README.md) and install `search/requirements.txt`. With the
native profiles built and `QA_DIR` set, run from the repository root.

```sh
python -m unittest postings.test_candidates
python -m postings.candidates > /tmp/candidates.jsonl
```

CI runs one full pass, checks the frozen baseline evidence ranks and
requires both posting implementations to agree.
