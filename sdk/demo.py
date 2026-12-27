"""Run offline with the installed wheel."""
from blood_ingest import Index, parser

parts = []
callbacks = {
    "on_part_begin": lambda: parts.append(bytearray()),
    "on_part_data": lambda data, a, b: parts[-1].extend(data[a:b]),
}
upload = parser("blood")(b"demo", callbacks)
for piece in (b"--demo\r\n\r\nParis is in France.\r\n--de", b"mo--\r\n"):
    upload.write(piece)
upload.finalize()
with Index([part.decode() for part in parts], postings="blood") as index:
    print(index.lookup("paris"), index.search("France"))
