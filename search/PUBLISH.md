# When should an upload become searchable?

![Timing from first read to verified lookup on two databases](publish.png)

[The TCP trial](../native/STREAMS.md) kept digests private until completion.
[The index trial](DATABASES.md) loaded text that had already been decoded.
This [integration experiment](publish.py) sends actual multipart bytes to
each parser, writes the title and body through callbacks and searches from
an independent database connection. The question is whether a reader can
ever see half a replacement at the checkpoints below.

```mermaid
sequenceDiagram
  participant U as Upload
  participant W as Writer
  participant R as Independent reader
  U->>W: Title complete, body still incoming
  W->>W: Replace old rows inside transaction
  R->>R: Old title and body visible
  alt Missing closing boundary
    W->>W: Roll back
    R->>R: Old title and body visible
  else Closing boundary parsed
    W->>W: Both rows indexed privately
    R->>R: Old title and body visible
    U->>W: Clean EOF and parser finalization
    W->>W: Commit
    R->>R: New title and body visible
  end
```

## Show me

Use [the native build tools](../native/README.md) and run as a non-root
user on Linux x86-64 with Python 3.12. The temporary PostgreSQL instance
uses a private Unix socket. SQLite uses a temporary file in WAL mode.
No existing database, model or dataset is needed.

```sh
python -m pip install -r search/requirements.txt -r search/db-requirements.txt -r parity/requirements.txt
sh native/build.sh
python -m unittest search.test_publish
python -m search.publish --smoke > /tmp/publish-smoke.jsonl
python -m search.publish --report < /tmp/publish-smoke.jsonl
python -m search.publish > /tmp/publish.jsonl
python -m search.publish --report < /tmp/publish.jsonl
```

The original document contains “orbit”. Its replacement contains “comet”.
Each trial checks the partial title on the writer, the old text on the
reader, rollback after truncation, and isolation after the end callback.
The timed run follows a fresh reset to the small original. The reader must
find the two new parts by full-text query. We verify stored text byte for
byte after decoding and repeat the replacement to check that retries leave
exactly two rows. The SQLite tests also raise an exception after the end
callback to exercise rollback before EOF.

## Time to the first confirmed hit

The clock includes parsing, copies, UTF-8 decoding, SQL writes, commit and
the second connection's first full-text lookup. Fixture construction,
connection setup, visibility probes, text comparison and retry are outside.
The first chunk carries the title and both headers. The rest arrives in
the listed read size including a final short read. [Saved measurements](publish.jsonl)
are medians when grouped over four trials with alternating parser order.

| Database | Body KiB | Read KiB | Python ms | Blood ms |
| --- | ---: | ---: | ---: | ---: |
| SQLite | 256 | 4 | 3.43 | 3.34 |
| SQLite | 256 | 64 | 2.69 | 3.34 |
| SQLite | 2,048 | 4 | 25.52 | 27.71 |
| SQLite | 2,048 | 64 | 23.27 | 24.29 |
| PostgreSQL | 256 | 4 | 26.90 | 25.57 |
| PostgreSQL | 256 | 64 | 27.26 | 23.96 |
| PostgreSQL | 2,048 | 4 | 189.20 | 215.24 |
| PostgreSQL | 2,048 | 64 | 193.28 | 194.59 |

All 64 trials passed the checkpoints. At 2 MiB the database choice moved
the median far more than parser choice. Blood trailed Python in all four
2 MiB cells on this shared host. Four runs per cell cannot establish a
stable ordering. FTS5 and PostgreSQL simple text search plus GIN differ in
tokenization, storage and client overhead. No query plan is forced.

This fixture owns a whole database for one document. Each part is buffered
in memory and the write transaction spans the upload. A slow sender could
block another writer. Retries repeat all indexing work, even though the
visible state is idempotent. For a reusable service, test private staging
with a short version switch and concurrent writers. Measure lock wait and
time to a correct citation on natural documents. The repeated text and
marker lookup here only exercise publication, without retrieval ranking.
