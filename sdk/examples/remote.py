"""Publish a pair of documents to Shelf and check the returned citations."""
from argparse import ArgumentParser

from blood_ingest.client import SnapshotClient


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("origin", help="Trusted Shelf origin, e.g. http://127.0.0.1:8080")
    client = SnapshotClient(parser.parse_args().origin)
    docs = ["🧭 The capital of France is Paris.", "The Colosseum is in Rome."]
    key = client.publish(docs)
    cases = [("What is the capital of France?", "Paris"), ("Where is the Colosseum?", "Rome")]
    for question, expected in cases:
        result = client.query(key, question)
        doc, offset, answer = result["doc"], result["offset"], result["answer"]
        if not docs[doc].startswith(answer, offset):
            raise ValueError("Citation does not resolve in the original document")
        if answer != expected:
            raise ValueError(f"Expected {expected} for {question}, received {answer}")
        print(f"{question} → {answer} (document {doc}, offset {offset})")


if __name__ == "__main__":
    main()
