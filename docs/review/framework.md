# FastAPI, temporary files and ingestion

[All review areas](README.md)

Identify the cost of rolling files to disk and the point where extraction can start.

## PR 11

**Set the rules for comparing FastAPI uploads**

[#10](https://github.com/mithunramesh19/blood-multipart/pull/10) → **[#11](https://github.com/mithunramesh19/blood-multipart/pull/11)** → [#12](https://github.com/mithunramesh19/blood-multipart/pull/12) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/11/files) · [`framework/PROTOCOL.md`](https://github.com/mithunramesh19/blood-multipart/blob/b933ca13e79c6c9a49de46f11422b0c6c0ddefbe/framework/PROTOCOL.md)

Define what [#13](https://github.com/mithunramesh19/blood-multipart/pull/13) must hold constant when comparing FastAPI uploads above and below the spool threshold.

- [ ] **Decision.** Verify file contents and distinguish in-memory from rolled files. Larger requests also hash more bytes.
- [ ] **Open question.** How much time belongs to storage and hashing rather than parsing? See [#15](https://github.com/mithunramesh19/blood-multipart/pull/15).

## PR 12

**Call the Blood parser from Python in the same process**

[#11](https://github.com/mithunramesh19/blood-multipart/pull/11) → **[#12](https://github.com/mithunramesh19/blood-multipart/pull/12)** → [#13](https://github.com/mithunramesh19/blood-multipart/pull/13) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/12/files) · [`native/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/7ae97fe691fd51054fee02fc6cb7a20f301d873b/native/README.md)

Let [#13](https://github.com/mithunramesh19/blood-multipart/pull/13) replace the parser inside Python while preserving the callback contract tested in [#1](https://github.com/mithunramesh19/blood-multipart/pull/1).

- [ ] **Decision.** Use an in-process native library to remove subprocess startup. Each event still crosses into Python.
- [ ] **Open question.** Can batching reduce crossings without changing event order or error handling? See [#30](https://github.com/mithunramesh19/blood-multipart/pull/30).

## PR 13

**Measure FastAPI uploads with and without Blood**

[#12](https://github.com/mithunramesh19/blood-multipart/pull/12) → **[#13](https://github.com/mithunramesh19/blood-multipart/pull/13)** → [#14](https://github.com/mithunramesh19/blood-multipart/pull/14) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/13/files) · [`framework/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/816d191e97fa524f40739a45297b0422682f89e0/framework/README.md)

Test the [#12](https://github.com/mithunramesh19/blood-multipart/pull/12) adapter inside FastAPI under the conditions defined in [#11](https://github.com/mithunramesh19/blood-multipart/pull/11).

- [ ] **Decision.** Keep the endpoint fixed and report each concurrency and size separately. The single-client small-file runs favored Python.
- [ ] **Open question.** Are the near-even 2 MiB results stable across run order and storage settings?

## PR 14

**Compare FastAPI uploads across eight file formats**

[#13](https://github.com/mithunramesh19/blood-multipart/pull/13) → **[#14](https://github.com/mithunramesh19/blood-multipart/pull/14)** → [#15](https://github.com/mithunramesh19/blood-multipart/pull/15) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/14/files) · [`formats/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/17d1e490cf99635c34a63c88d9c9012945eac566/formats/README.md)

Check whether [#13](https://github.com/mithunramesh19/blood-multipart/pull/13) generalizes to eight file formats and whether benchmark order affects the winner.

- [ ] **Decision.** Verify digests and reverse run order. A successful upload says nothing about extraction quality.
- [ ] **Open question.** Which differences remain after 26 of 64 settings changed winners?

## PR 15

**Isolate the cost of temporary storage in FastAPI**

[#14](https://github.com/mithunramesh19/blood-multipart/pull/14) → **[#15](https://github.com/mithunramesh19/blood-multipart/pull/15)** → [#16](https://github.com/mithunramesh19/blood-multipart/pull/16) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/15/files) · [`formats/STAGES.md`](https://github.com/mithunramesh19/blood-multipart/blob/e593965d8b62d5ad1b7ce72e72721aa2e6301047/formats/STAGES.md)

Explain why parser improvements from [#12](https://github.com/mithunramesh19/blood-multipart/pull/12) can disappear in FastAPI by timing storage and endpoint work separately.

- [ ] **Decision.** Use direct ASGI calls to isolate stages. Exclude network latency from the interpretation.
- [ ] **Open question.** How much memory would avoiding disk cost under concurrent load? See [#16](https://github.com/mithunramesh19/blood-multipart/pull/16).

## PR 16

**Measure the memory cost of keeping concurrent FastAPI uploads in RAM**

[#15](https://github.com/mithunramesh19/blood-multipart/pull/15) → **[#16](https://github.com/mithunramesh19/blood-multipart/pull/16)** → [#17](https://github.com/mithunramesh19/blood-multipart/pull/17) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/16/files) · [`formats/STAGES.md`](https://github.com/mithunramesh19/blood-multipart/blob/0c8db936933457ae9a3e7193a89a80daa851f680/formats/STAGES.md)

Measure the memory tradeoff of changing the spool threshold identified in [#15](https://github.com/mithunramesh19/blood-multipart/pull/15).

- [ ] **Decision.** Compare bursts with different storage paths. Process RSS includes the client and cannot set a worker budget alone.
- [ ] **Open question.** Does the tradeoff change for many files in one request as tested in [#22](https://github.com/mithunramesh19/blood-multipart/pull/22)?

## PR 17

**Start extracting text while the next document is still arriving**

[#16](https://github.com/mithunramesh19/blood-multipart/pull/16) → **[#17](https://github.com/mithunramesh19/blood-multipart/pull/17)** → [#18](https://github.com/mithunramesh19/blood-multipart/pull/18) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/17/files) · [`formats/STAGES.md`](https://github.com/mithunramesh19/blood-multipart/blob/77204f04fa692eca309d85aa8d1ec82ed813b26b/formats/STAGES.md)

Start extracting an early document while the next part arrives, enabling passage creation in [#18](https://github.com/mithunramesh19/blood-multipart/pull/18).

- [ ] **Decision.** Treat intermediate text as provisional until the whole upload completes. Both parsers reach the same byte position.
- [ ] **Open question.** Can cancellation reliably discard every intermediate result after a later part fails?
