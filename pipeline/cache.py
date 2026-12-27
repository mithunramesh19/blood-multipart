"""Compatibility adapter for the original full-document pipeline."""
from blood_ingest import SnapshotStore


def lookup(folder, docs, splitter):
    """Return (open Index, built here, content key). Caller closes the Index."""
    store = SnapshotStore(folder)
    key, built = store.ensure(docs, splitter=splitter)
    return store.open(key), built, key
