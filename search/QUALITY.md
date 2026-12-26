# Does the first search result contain the answer?

[Six questions and expected evidence](quality.py) were fixed before scoring.
Run `python -m search.quality` with the [local model](README.md) and
`python -m unittest search.test_quality` from the repository root.
The test compares all six retrieved passages and offsets across both
scanners. The ranking probe indexes nine repository Markdown files directly.
It isolates retrieval after extraction, so it has no parser arm.

| Words | Correct source at rank 1 | Source and evidence at rank 1 |
| ---: | ---: | ---: |
| 64 | 1/6 | 0/6 |
| 128 | 2/6 | 1/6 |
| 256 | 1/6 | 1/6 |

[All 18 results](quality.jsonl) include the source and character offset.
A hit requires the designated file and exact supporting snippet. This can
miss alternative correct passages. At 128 words the extraction question
found the right file but missed the byte count. The synthetic last-passage
test detects wiring failures, but says little about retrieving useful
evidence. Keep this small development set separate from a future blind
evaluation. Test lexical ranking on these same passages before spending
more compute on embeddings.
