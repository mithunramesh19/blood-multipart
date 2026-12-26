# Search during multipart ingestion

Run from the repository root with Python 3.12 or newer.
`python -m unittest search.test_chunks` checks the [passage splitter](chunks.py).

After #17 decodes a complete part, split its text into nonoverlapping groups
of 128 whitespace-separated words. Character offsets let search return the
original passage even if the same sentence appears twice. This preserves
internal whitespace and skips blank text. A term crossing a passage boundary
can lose context. Word count does not bound bytes or model tokens.

## Local embeddings

Use a clean environment. Fetch the MIT-licensed
[Potion base 8M](https://huggingface.co/minishlab/potion-base-8M) weights once.
The script checks all three files against pinned SHA-256 digests.

```sh
python -m pip install -r framework/requirements.txt -r search/requirements.txt
export POTION_DIR="$(mktemp -d)"
sh search/model.sh
python -m unittest search.test_embeddings
```

Keep POTION_DIR set for subsequent runs. The same local Model2Vec encoder
produces unit-length 256-dimensional passage and query vectors. Their dot
product gives cosine similarity. These static embeddings are cheap to run on
CPU and can miss context. The small ranking check verifies wiring only.
