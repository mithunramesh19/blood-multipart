# Can the installed wheel reproduce the same evidence?

The [SDK](README.md) built in a clean environment matched SQLite's ordered
top three for all 48 questions in every configuration. It found an annotated
answer span at rank one for 38 and within three for 43. The other five
questions still lack supporting evidence. No model inference runs here.

## Reproduce

Build the wheel and install it with the SDK instructions. Use that clean
interpreter from the repository root. Set QA_DIR to a dedicated directory
and fetch the two pinned datasets before running the comparison.
Keep sdk/src off PYTHONPATH so the installed package supplies the code.

```sh
sh search/squad.sh
bash pipeline/unseen.sh
python -m sdk.new_wiki > /tmp/new_wiki.jsonl
```

The [probe](new_wiki.py) uses the original article audit and question order.
First it splits with Python and ranks using SQLite. It independently builds
exact postings by case folding, regex tokenization and per-passage deduplication.
Every test arm uses Blood splitting. The exact engine selects both encoding
and inversion. Ranked search runs independently of the exact lists. Each
build checks all 1,985 passage tuples, 18,955 exact lists and 144 ordered
retrieval tuples including text, document number and offset. Any mismatch
aborts the command.

## What Blood changes

[12 installed-wheel builds](new_wiki.jsonl) in two opposite orders on
shared Linux x86-64, CPython 3.12. Query times are medians of the two
per-build medians. The timer for building includes splitting, posting lists,
SQLite FTS5 and any secondary ranker. Validation lies outside those clocks.

| Exact engine | Ranker | Median build ms | Median query ms |
| --- | --- | ---: | ---: |
| Python | SQLite | 158.639 | 2.347 |
| Python | Python | 389.235 | 2.021 |
| Python | Blood | 385.706 | 0.291 |
| Blood | SQLite | 227.976 | 2.717 |
| Blood | Python | 296.443 | 1.947 |
| Blood | Blood | 296.249 | 0.286 |

The Blood scorer reduced the median cost of repeated searches. Building
the additional scoring structure took time. With SQLite ranking alone
the Blood exact engine had a slower median build here. Two trials give
limited information about variability. Keep SQLite as the default until
the workload justifies a second index. The frozen questions check
compatibility for these inputs only, especially for phrase handling.

[Follow the anomalous build into 32 fresh processes](PROFILE_WIKI.md).
The two-sample regression did not reproduce in that comparison.
