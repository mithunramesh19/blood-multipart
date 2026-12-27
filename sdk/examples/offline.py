"""Split documents once and search them from a fresh store handle."""
from tempfile import TemporaryDirectory

from blood_ingest import SnapshotStore


def main() -> None:
    docs = ["🧭 The capital of France is Paris.", "Rome is in Italy."]
    with TemporaryDirectory() as folder:
        key = SnapshotStore(folder).publish(docs)
        reader = SnapshotStore(folder)
        for term in ("France", "Italy"):
            hits = reader.search(key, term, limit=1)
            if not hits:
                raise RuntimeError(f"No passage for {term}")
            doc, offset, passage = hits[0]
            if term not in passage or not docs[doc].startswith(passage, offset):
                raise ValueError("Passage does not resolve in the original document")
            print(f"{term} → document {doc}, offset {offset}: {passage}")


if __name__ == "__main__":
    main()
