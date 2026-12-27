"""Run offline with the installed wheel."""
from tempfile import TemporaryDirectory
from blood_ingest import Index, SnapshotStore, parser

parts = []
callbacks = {
    "on_part_begin": lambda: parts.append(bytearray()),
    "on_part_data": lambda data, a, b: parts[-1].extend(data[a:b]),
}
upload = parser("blood")(b"demo", callbacks)
for piece in (b"--demo\r\n\r\nParis is in France.\r\n--de", b"mo--\r\n"):
    upload.write(piece)
upload.finalize()
docs = [part.decode() for part in parts]
with Index(docs, postings="blood") as index:
    print(index.lookup("paris"), index.search("France"))

with TemporaryDirectory() as folder:
    key = SnapshotStore(folder).publish(docs)
    reader = SnapshotStore(folder)
    assert reader.ensure(docs) == (key, False)
    print(key, reader.search(key, "France"))
