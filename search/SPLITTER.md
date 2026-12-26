# Does native passage splitting preserve the citation offsets?

Use CPython on Linux x86-64 with Blood 0.0.23, Clang and LLD 19 on PATH.
Start with the [held-out corpus setup](HELDOUT.md), keeping QA_DIR set.
The shared library is optional and independent of the multipart bridge.
Build it before testing or its integration tests will skip.

```sh
sh search/build_split.sh
python -m unittest search.test_blood_split
python -m search.split_bench > /tmp/splits.jsonl
python -m search.split_bench --report < /tmp/splits.jsonl
```

[The scanner](splitter/split.blood) tracks the next window's start while
scanning the current window. A new Markdown heading resets overlap exactly
where [the reference](heldout.py) would. The adapter uses Python for windows
with over 50% overlap. All four measured settings take the native path.

[The adapter](blood_split.py) converts the text to native-endian UTF-32,
so even non-BMP characters each occupy one slot. The shared library reads
the CPython bytes buffer as aligned 32-bit words on the tested platform.
It never holds a pointer after returning. The copy costs four bytes per
character, plus a separate output array of offset pairs. When the array
fills, Blood returns the required size and the adapter retries. More
memory is a tradeoff for preserving the exact Python citation coordinates.

Each run scans the two full volumes. The timer includes encoding, allocation,
scanning and producing the Python list of character spans. Outside the timer
the benchmark checks every offset against the Python baseline. Both paths
warm up before each visit. The second visit reverses layout and scanner
order. There are 24 pairs, six per layout. Passage slicing, multipart
parsing, indexing, ranking and answering are outside this timing boundary.

## Measured on shared Linux x86-64, CPython 3.12.14

[Raw times](splits.jsonl). Times are medians over six scans per arm. Compute
the ratio for each adjacent Python/Blood pair before taking its median.

| Layout | Python ms | Blood ms | Median paired ratio |
| --- | ---: | ---: | ---: |
| Fixed | 31.513 | 6.041 | 5.29× |
| Overlap | 92.549 | 7.435 | 14.15× |
| Heading | 51.552 | 6.716 | 7.55× |
| Both | 96.217 | 7.384 | 14.41× |

The Python overlap implementation materializes a list of every word span.
The native scanner avoids that list. The measured difference includes
the algorithm change. Verify total answer latency and peak memory before
deciding whether the extra build and UTF-32 copy are worthwhile.

## Does it help an answer arrive sooner?

Use the [reader setup](ANSWERS.md) and rebuild both native libraries from
this checkout. The parser now includes [event batching](../native/README.md#batching-native-events).
The original parser-only observations came from an earlier commit.

```sh
sh native/build.sh
sh search/build_split.sh
python -m unittest search.test_answer search.test_cross_report search.test_blood_split
python -m search.cite blood 571153422419e3140095557e --blood-split
python -m search.crossed > /tmp/crossed.jsonl
python -m search.cross_report < /tmp/crossed.jsonl
```

The [four-way driver](crossed.py) checks every offset on both volumes
before starting. It warms each combination and rotates the starting arm
over 24 questions. Pass two reverses questions and visit order. Each
request rebuilds the full index and asks the same reader once. The
[validator](cross_report.py) checks every source span against the earlier
parser-only control and every label against the pinned corpus. Missing
or reordered trials invalidate the run.

Compare paired times on the same question within a pass. The ratio is
the median of baseline time divided by candidate time. The index timer
includes splitting, slicing, SQLite insertion, retrieval and cleanup.
The shared interpreter cannot compare per-arm peak memory. The default
Python splitter remains available without the extra library.

## Four-way results

[192 raw attempts](crossed.jsonl) on shared x86-64 Linux, CPython 3.12.14.
The same 15/24 questions succeeded in every arm and both passes. The other
nine returned incorrect spans. Each cell gives forward / reverse medians
in milliseconds. Compare within this run. Shared-host load changed since
the original parser-only test.

| Multipart | Splitter | Correct cited answer | Index and retrieval on successes | All attempts |
| --- | --- | ---: | ---: | ---: |
| Python | Python | 531 / 498 | 208 / 215 | 488 / 478 |
| Blood | Python | 483 / 486 | 210 / 213 | 483 / 480 |
| Python | Blood | 378 / 395 | 103 / 105 | 378 / 369 |
| Blood | Blood | 390 / 372 | 117 / 108 | 384 / 360 |

The combined Blood path won all 30 matched successes against Python
with median paired speed ratios of 1.33× and 1.36×. Switching only the
splitter also won all 30 with either parser. The Python parser gained
1.25× / 1.31× and the Blood parser gained 1.20× / 1.32× from that switch.
With the Blood splitter already enabled, switching the parser gave
0.998× / 1.004×. Treat that difference as inconclusive.

The scanner is the useful change here. It preserves citations and works
with either parser. The benefit includes avoiding the baseline list of
per-word spans. Compare against a streaming Python implementation and
measure memory under concurrent load before enabling it by default.
