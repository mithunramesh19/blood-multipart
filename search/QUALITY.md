# Does the first search result contain the answer?

[Six questions and expected evidence](quality.py) were selected before scoring. The sixth was corrected after review as described below.
Run `python -m search.quality` with the [local model](README.md) and
`python -m unittest search.test_quality` from the repository root.
The test compares all six retrieved passages and offsets across both
scanners. The ranking probe indexes nine repository Markdown files directly.
It isolates retrieval after extraction, so it has no parser arm.

| Words | Correct source at rank 1 | Source and evidence at rank 1 |
| ---: | ---: | ---: |
| 64 | 2/6 | 1/6 |
| 128 | 2/6 | 2/6 |
| 256 | 2/6 | 2/6 |

[All 18 results](quality.jsonl) include the source and character offset.
A hit requires the designated file and exact supporting snippet. This can
miss alternative correct passages. Review identified that #25 asked for
file bytes before extraction while the evidence counts wire bytes at first
text delivery. After correcting that question we reran all methods and
widths. At 128 words vector evidence at rank one rose from 1/6 to 2/6.
Treat this as a development set, especially given that sensitivity.

## How much evidence fits in three results?

Run `python -m search.lexical` with SQLite FTS5 (tested with SQLite 3.53.1).
The [54 results](lexical.jsonl) record the first three filenames and
character offsets, plus the first rank containing the designated evidence.
The probe checks that every expected snippet exists in a single passage
at each width. A miss here is a ranking failure against that label.

| Words | Vector | BM25 | Reciprocal rank fusion |
| ---: | ---: | ---: | ---: |
| 64 | 2/6 | 4/6 | 3/6 |
| 128 | 2/6 | 4/6 | 2/6 |
| 256 | 2/6 | 4/6 | 4/6 |

SQLite ranks passages containing any query term with English Porter
stemming. Fusion adds 1 / (60 + rank) across the full vector and matching
lexical lists, breaking ties by first appearance. All three methods use
the same source spans. Three passages at 256 words can cost four times
as many words as three at 64. Result counts stay constant while
model token budgets vary.

No method retrieved the HTTP status-code evidence in three results at any
width. Keep keyword search as a baseline for technical documents. Before
choosing a default, freeze new questions from unseen files, label alternate
supporting spans, cap retrieved tokens and measure verified evidence
latency including retrieval. This test scores retrieved passages only.
