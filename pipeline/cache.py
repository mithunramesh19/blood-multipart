"""Immutable FTS5 snapshots in a trusted, shared Linux directory."""
from fcntl import LOCK_EX, flock
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from blood_ingest import Index


# Bump when passage boundaries, tokenizer, schema or SDK snapshot format change.
VERSION = b"blood-ingest/fts5/1"


def lookup(folder, docs, splitter):
    """Return (open Index, built here, content key). Caller closes the Index."""
    if splitter not in ("python", "blood"):
        raise ValueError("Expected python or blood")
    if isinstance(docs, (str, bytes)):
        raise TypeError("Expected a collection of documents")
    docs = tuple(docs)
    digest = sha256(VERSION)
    for text in (splitter, *docs):
        if not isinstance(text, str):
            raise TypeError("Expected decoded text")
        raw = text.encode("utf-8")
        digest.update(len(raw).to_bytes(8, "big"))
        digest.update(raw)
    key = digest.hexdigest()
    folder = Path(folder)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / (key + ".sqlite")
    if path.exists():
        return Index.open(path), False, key

    # Keep lock files. Unlinking a live lock would let another writer bypass it.
    with (folder / (key + ".lock")).open("a") as lock:
        flock(lock, LOCK_EX)
        if path.exists():
            return Index.open(path), False, key
        with TemporaryDirectory(dir=folder, prefix=".building-") as stage:
            pending = Path(stage) / "index.sqlite"
            with Index(docs, splitter=splitter) as index:
                index.save(pending)
            with pending.open("rb") as snapshot:
                os.fsync(snapshot.fileno())
            pending.replace(path)
            directory = os.open(folder, os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        return Index.open(path), True, key
