"""Immutable FTS5 snapshots in a trusted, shared Linux directory."""
from fcntl import LOCK_EX, flock
from hashlib import sha256
import os
from pathlib import Path
import re
import sqlite3
from stat import S_ISREG
from tempfile import TemporaryDirectory

from . import Index, _engine


# Bump when passage boundaries, tokenizer, schema or snapshot format change.
VERSION = "blood-ingest/fts5/2"


def _key(docs, splitter):
    digest = sha256(VERSION.encode())
    for text in (splitter, *docs):
        if not isinstance(text, str):
            raise TypeError("Expected decoded text")
        raw = text.encode("utf-8")
        digest.update(len(raw).to_bytes(8, "big"))
        digest.update(raw)
    return digest.hexdigest()


class SnapshotStore:
    """Publish once and open by content ID across local processes."""

    def __init__(self, folder):
        self.folder = Path(folder)
        if self.folder.is_symlink():
            raise ValueError("Expected a real snapshot directory")

    def open(self, snapshot_id):
        """Return a read-only Index. The caller must close it."""
        if not isinstance(snapshot_id, str) or not re.fullmatch("[0-9a-f]{64}", snapshot_id):
            raise ValueError("Expected a lowercase SHA-256 ID")
        path = self.folder / f"{snapshot_id}.sqlite"
        if not S_ISREG(path.lstat().st_mode):
            raise ValueError("Expected a regular snapshot file")
        try:
            index = Index.open(path)
            try:
                rows = index._db.execute("SELECT id, version FROM snapshot LIMIT 2")
                if rows.fetchall() != [(snapshot_id, VERSION)]:
                    raise ValueError("Snapshot ID or version mismatch")
                index._db.execute("SELECT path,start,body,rank FROM docs(?) LIMIT 0", ("probe",))
                return index
            except BaseException:
                index.close()
                raise
        except sqlite3.DatabaseError as exc:
            raise ValueError("Invalid FTS5 snapshot") from exc

    def search(self, snapshot_id, question, limit=3):
        """Open for one query, then release the SQLite connection."""
        with self.open(snapshot_id) as index:
            return index.search(question, limit)

    def publish(self, docs, *, splitter="blood"):
        """Return the ID of a new or previously published snapshot."""
        return self.ensure(docs, splitter=splitter)[0]

    def _exists(self, key):
        try:
            with self.open(key):
                return True
        except FileNotFoundError:
            return False

    def ensure(self, docs, *, splitter="blood"):
        """Return (ID, built here). Only one writer per ID constructs a snapshot."""
        _engine(splitter)
        if isinstance(docs, (str, bytes)):
            raise TypeError("Expected a collection of documents")
        docs = tuple(docs)
        key = _key(docs, splitter)
        if self._exists(key):
            return key, False

        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Keep lock files. Unlinking a live lock lets a second writer bypass it.
        lock = self.folder / f"{key}.lock"
        if lock.is_symlink():
            raise ValueError("Expected a real lock file")
        with lock.open("a") as stream:
            flock(stream, LOCK_EX)
            if self._exists(key):
                return key, False
            with TemporaryDirectory(dir=self.folder, prefix=".building-") as stage:
                pending = Path(stage) / "index.sqlite"
                with Index(docs, splitter=splitter) as index:
                    index._db.execute("CREATE TABLE snapshot(id TEXT, version TEXT)")
                    index._db.execute("INSERT INTO snapshot VALUES (?, ?)", (key, VERSION))
                    index._db.commit()
                    index.save(pending)
                with pending.open("rb") as snapshot:
                    os.fsync(snapshot.fileno())
                pending.replace(self.folder / f"{key}.sqlite")
                directory = os.open(self.folder, os.O_DIRECTORY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            return key, True
