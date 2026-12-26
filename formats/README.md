# Does the upload path behave differently across files?

[Follow the storage experiment](STAGES.md) to see what changed when we kept file bytes fixed and varied the spool threshold.

## 1 · Start with the same bytes

A multipart parser finds boundaries and separates the file from the caption.
It does not decode an image, scan Parquet columns or extract PDF text. Both
FastAPI processes receive exactly the same binary file as
`application/octet-stream`, including its real filename. They must return
matching size, filename, caption and SHA-256. Only the parser label differs.

We generated two examples per extension to bracket the
[1 MiB rollover](../framework/WALKTHROUGH.md). Readers reopen each file before
the comparison. All 16 files were within 0.8% of their size targets here.
The [raw batches](../results/formats-http.jsonl) include exact byte counts,
hashes, individual latencies, sampled worker memory and throughput.

| Files | What is inside | What this misses |
|---|---|---|
| JSON, CSV | Seeded integer records | Nested data, long strings, escaping |
| Parquet | Two uncompressed 64-bit columns | Compression and query cost |
| JPEG (.jpg), PNG | Seeded RGB textures | Real photos, thumbnails and decoding |
| PDF, DOCX, PPTX | One embedded image per document | Text-heavy layouts, multi-page work, OCR |

Use these as **paired examples**. A single fixture per size cannot establish
that any extension is inherently faster. Similar bytes in the image-heavy
documents further limit how representative the sample is.

## 2 · Read one cell

Pick a row and client count. The two numbers are Blood divided by Python on
the first and second pass. For throughput 1.20 means 20% more bytes per
second. For latency or memory 0.80 means 20% less. Green favors Blood and
rose favors Python only if both ratios are beyond the same side of the 5%
band. Shading uses unrounded values. The band is a visual aid, not statistical
evidence. Gray includes both reversals and small differences.

![HTTP throughput ratios](../docs/formats-speed.png)

**The winner changed in 26 of 64 settings.** Blood delivered over 5% higher
throughput in both passes for 15 settings. Python passed the same ratio-band
test in 11. The other 38 include reversals and near ties. All 25,600 timed
responses passed verification.

For example, with 100 clients uploading small PNG files, Blood delivered
1.99× and 2.85× Python's throughput. For JPEG at the same target size it
delivered 0.71× and 0.62×. The endpoint never decodes either image. To
explain this gap, randomize more payloads per format and compare the same
bytes under different filenames before attributing it to content.

## 3 · Check response time and memory before choosing a design

![HTTP p95 latency ratios](../docs/formats-latency.png)

p95 is the 95th fastest of 100 requests in a batch. With 100 clients, every
client submits once. This is a burst. With one client, requests are sequential
and can reuse a connection. These figures do not predict sustained capacity.

![Process RSS ratios](../docs/formats-memory.png)

RSS includes the interpreter and allocations retained from previous batches.
Five warmups per fixture per parser precede the timed work. Workers stay alive
across all file types and both passes. The 5 ms sampling target can miss short
peaks. Do not interpret this chart as memory allocated by a file type.
Start fresh workers per condition and record idle-to-peak growth before
choosing a memory budget.

## 4 · What the reviewer challenged

- **Order can change the answer.** This exploratory screen uses two visits
  instead of the [protocol's](../framework/PROTOCOL.md) four. Reverse file
  order and which server runs first on the second visit. Keep client counts
  ascending. The workers and load generator share one development host with
  rootless Docker and no fixed per-worker CPU or memory cap. Order reversal
  cannot eliminate background load, client limits or allocator history.
- **A larger spool threshold can hurt a busy service.** One 2 MiB file rolls
  over by default. Two 1 MiB files or eight 256 KiB files can all stay in
  memory. At 100 concurrent requests the latter cases could retain roughly
  200 MiB of file bytes alone. Test those three shapes in fresh workers before
  tuning a global threshold. None of these HTTP batches contain multiple files.
- **Do not dispatch by extension.** Vary chunking and storage independently.
  For Experiment C, separately time decoding, extraction, chunking and indexing
  against realistic text, photo and scan collections. Record when a user can
  search the first document and when the entire import finishes.

## Reproduce on Linux x86-64

Use the [same local Docker host requirements](../framework/README.md).
Run at the repository root with CPython 3.12. The recorded host used 3.12.14,
aiohttp 3.14.5 and the tested FastAPI image from PR #13. This experiment
generates synthetic documents locally. No user files are required.

```sh
python3 -m venv /tmp/formats-env
. /tmp/formats-env/bin/activate
python -m pip install -r formats/requirements.txt aiohttp==3.14.5 matplotlib==3.10.8
python -m unittest formats.test_fixtures formats.test_workload formats.test_report
corpus=$(mktemp -d)
python -m formats.fixtures "$corpus"
docker compose -f framework/compose.yaml up --build --wait -d
python -m formats.run "$corpus" > /tmp/formats-http.jsonl
python -m formats.report /tmp/formats-http.jsonl /tmp
```

Expect 256 batches of 100 valid responses plus worker metadata and a
completion record. Failed requests abort scoring. The reporter rejects
missing pairs, wrong order, mismatched hashes and inconsistent scores.
Run `python -m formats.report` with no arguments to replot the saved run.
When finished, run `docker compose -f framework/compose.yaml down`.
