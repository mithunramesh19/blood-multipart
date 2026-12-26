# Search during multipart ingestion

Run from the repository root with Python 3.12 or newer.
`python -m unittest search.test_chunks` checks the [passage splitter](chunks.py).

After #17 decodes a complete part, split its text into nonoverlapping groups
of 128 whitespace-separated words. Character offsets let search return the
original passage even if the same sentence appears twice. This preserves
internal whitespace and skips blank text. A term crossing a passage boundary
can lose context. Word count does not bound bytes or model tokens.
