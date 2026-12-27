# blood-ingest changes

## 0.2.0

- Added `SnapshotStore` for content-addressed publication and read-only
  search across processes sharing a trusted Linux directory.
- Added `blood_ingest.client.SnapshotClient` and `ServiceError` for the
  private Shelf HTTP service. The client needs only the Python standard
  library in addition to the installed package.
- Added installed examples under `blood_ingest.examples`.
- Retained `Index`, `parser` and `split` with their existing defaults.
  Existing standalone SQLite files still open with `Index.open`.
  Republish original documents to obtain version 2 store IDs. Older
  cache files lack the identity metadata required by the store.

## 0.1.0

- Introduced the Linux x86-64 wheel with a multipart callback parser,
  passage splitter, SQLite FTS5 ranked search and optional exact postings.
