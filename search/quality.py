"""Fixed evidence snippets selected before scoring any passage width."""
import json
from pathlib import Path

from search.embeddings import load_model
from search.index import Index

CASES = [
    ("Which license covers the original HTTP test fixtures?", "parity/README.md", "Apache 2.0 license"),
    ("What exit status indicates a truncated command line input?", "PARSER.md",
     "1 for malformed or truncated input"),
    ("What status codes do the two servers return for an unfinished upload?", "framework/README.md",
     "HTTP 200 with python-multipart and 400 with Blood"),
    ("Which limits should the application enforce on incoming parts?", "PRODUCT.md",
     "backpressure, total byte and part limits"),
    ("Which native interface permissions does the adapter need?", "native/README.md",
     "Only this adapter gets FFI permissions"),
    ("How many wire bytes have arrived when the first Markdown text is delivered?", "formats/STAGES.md",
     "327,680 of 2,359,463"),
]

FILES = ("README.md", "PARSER.md", "PRODUCT.md", "framework/README.md",
         "framework/PROTOCOL.md", "formats/README.md", "formats/STAGES.md",
         "parity/README.md", "native/README.md")


def evaluate(model, words):
    index = Index(model)
    for path in FILES:
        index.add(path, Path(path).read_text(encoding="utf8"), words=words)
    return [index.search(question) for question, _, _ in CASES]


def main():
    model = load_model()
    for width in (64, 128, 256):
        hits = evaluate(model, width)
        for (question, source, evidence), (path, offset, passage) in zip(CASES, hits, strict=True):
            print(json.dumps(dict(words=width, question=question, source=path, offset=offset,
                                  correct_source=source == path,
                                  evidence=source == path and evidence in passage)))


if __name__ == "__main__":
    main()
