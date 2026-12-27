# Did native postings really slow down the new-wiki build?

![Build time and traced allocation peaks for the installed SDK](profile.png)

The [earlier comparison](NEW_WIKI.md) had two SQLite build times per path.
With Python encoding and inversion these were 165.84 and 151.44 ms.
With both stages in Blood they were 363.19 and 92.76 ms. The first Blood
reading dominates that two-sample midpoint. Those rows do not tell us why
it was slow. Keep both observations in the historical record.

## Isolate each stage

Run from the repository root with the [installed SDK](README.md) and the
[same two datasets](NEW_WIKI.md). Use the installed wheel interpreter
without sdk/src on PYTHONPATH.

```sh
python -m sdk.profile_wiki > /tmp/builds.jsonl
python -m sdk.profile_memory > /tmp/allocations.jsonl
```

The [timing probe](profile_wiki.py) starts 32 fresh processes. It fixes
the splitter to Blood and the ranker to SQLite, changing only exact-term
encoding and inversion. Four cyclic orders and their reverses place each
configuration in every slot twice. Process startup and corpus loading are
excluded. After timing, each child checks all source rows, all 18,955
exact posting lists and all 48 ordered top-three results against Python
splitting and postings with the same SQLite ranker.

[Recorded builds](profile_wiki.jsonl) on shared Linux x86-64, CPython 3.12.
Subtract adjacent cumulative timestamps within each trial. The first
interval includes the initial library load. The last includes the FTS5
build and release of transient Python objects. Values are medians in ms.

| Encoder | Inversion | Split | Encode | Invert | FTS5 and cleanup | Total |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Python | Python | 7.34 | 85.12 | 15.67 | 39.36 | 164.57 |
| Python | Blood | 8.32 | 106.41 | 2.05 | 38.69 | 160.22 |
| Blood | Python | 7.39 | 48.91 | 13.99 | 46.33 | 113.64 |
| Blood | Blood | 7.33 | 48.62 | 0.99 | 37.30 | 95.18 |

Both Blood stages won eight of eight pairs. The median of paired wall
ratios was 1.62× and CPU ratios 1.59×. Blood avoids constructing a Python
word object per occurrence and writes posting IDs to a flat array.
The Python encoder medians vary by 21 ms despite unchanged code. This
experiment supports the faster combined build but cannot establish that
each independent swap always helps. There is no inference or upload here.

## Temporary allocation cost

[Separate tracing](profile_memory.jsonl) uses one untimed pass per arm after
warming the libraries. Python's tracemalloc excludes native SQLite memory.
Both Python stages peaked at 13.93 MiB and held 8.73 MiB at return. Both
Blood stages peaked at 26.80 MiB during encoding and held 3.44 MiB at
return. Case folding a joined Unicode corpus temporarily holds large buffers.
The raw RSS counters are process lifetime peaks and include the corpus
loader. They cannot measure these transient allocations in isolation.

[The separate memory experiment](CASEFOLD.md) cut the peak to 14.70 MiB
by folding one passage at a time. It won 7 of 16 speed comparisons. We
kept it out of the wheel and preserved both runs for review.
