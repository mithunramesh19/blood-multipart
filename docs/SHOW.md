# What survives the next experiment?

Each numbered diagram below links to a PR. Read the [upload decisions](UPLOADS.md)
and [search decisions](SEARCH.md) for commands, expected results and limitations.
Run `python ci/replay.py --read 11 14 15` to inspect the storage decision or
`python ci/replay.py 11 14 15` to test its pinned revisions after [setup](../ci/README.md).
Regenerate the diagrams with `python docs/figures/render.py` using Pillow and DejaVu Sans.

## Three clocks that answer different questions

![Starlette spooling threshold](figures/11.png)

A FastAPI UploadFile writes individual files to a spool. Crossing its limit
moves the contents to disk. Reversing the format runs in #14 changed the
winner in 26 of 64 settings. Holding the file fixed and raising the limit
in #15 isolates the storage policy. A parser-only clock must skip the spool.

![Batching the language boundary](figures/30.png)

Blood returns offsets into the caller's bytes. A part with many headers
can generate many events for little data. Batching amortizes Python calls.
A borrowed view must expire before its buffer is reused. Test small and
large parts, retained suffixes, cancellation and exact bytes before allowing
a consumer to hold views across asynchronous work.

![Crossing parsers with splitters](figures/31.png)

A private search can succeed before the last boundary. Publish only after
validation. Cross each parser with each splitter and keep the same retrieval
and reader. A faster scanner can improve the time to a correct citation even
if changing the parser alone makes little difference.

## What would change the design?

| Earlier assumption | Next controlled comparison | Decision criterion |
| --- | --- | --- |
| #12 and #30 spend time copying | Borrowed views vs copied bytes with identical batch sizes | Exact bytes and shorter tails under concurrent reads |
| #31 needs a UTF-32 copy | Streaming UTF-8 spans vs current scanner across split code points | Equal source offsets and lower peak RSS |
| #21 insertion was cheap | Profile SQLite FTS5 build, refresh and query against a native postings list | Match ranked citations and beat the stronger refresh policy |
| #32 needs three passages | Calibrate on development data and freeze the rule before evaluation | Report lost answers alongside inference saved |
| #35 needs more parser state | Reject CR followed by non-LF in the existing suffix scan | Preserve overlapping boundaries and ordinary-read throughput |

## Browse all decisions

- [#1](https://github.com/mithunramesh19/blood-multipart/pull/1) · [Can we tell when an upload ends?](figures/1.png) — Three bodies ended silently in Python. Require a completion event. The fixture set cannot cover every possible split.
- [#2](https://github.com/mithunramesh19/blood-multipart/pull/2) · [Keep unfinished bytes between reads](figures/2.png) — A partial delimiter may still become payload on the next read. Eight headers per part is a real compatibility limit.
- [#3](https://github.com/mithunramesh19/blood-multipart/pull/3) · [Verify the bytes before timing](figures/3.png) — Median elapsed time was 22.25 ms in Blood and 115.98 ms in Python. Fresh processes include Python import time.
- [#4](https://github.com/mithunramesh19/blood-multipart/pull/4) · [Compare one browser upload twice](figures/4.png) — Both parsers receive identical bytes. Transfer has a separate clock. A 128 MiB file can occupy about 256 MiB of temporary storage.
- [#5](https://github.com/mithunramesh19/blood-multipart/pull/5) · [Take startup out of the loop](figures/5.png) — A new parser isolates each connection inside a warm worker. Length checks miss substitutions of the same size.
- [#6](https://github.com/mithunramesh19/blood-multipart/pull/6) · [Measure four workers under load](figures/6.png) — Blood throughput reached 10.4× for text and 2.4× for one binary. File count and content changed together.
- [#7](https://github.com/mithunramesh19/blood-multipart/pull/7) · [Inspect a burst at one client count](figures/7.png) — The dashboard pairs latency with throughput and memory. The heatmap shows a saved run. Only one live run fits at a time.
- [#8](https://github.com/mithunramesh19/blood-multipart/pull/8) · [Hold payload size constant](figures/8.png) — Blood’s throughput advantage rose from 2.17× to 10.83× at 100 clients. The extra framing also increases bytes on the wire.
- [#9](https://github.com/mithunramesh19/blood-multipart/pull/9) · [Can the sender explain long waits?](figures/9.png) — Blood waits of at least 40 ms fell from 29 and 11 to zero in both runs. The p99 improvement varied between runs.
- [#10](https://github.com/mithunramesh19/blood-multipart/pull/10) · [Separate parsing from transport](figures/10.png) — The same parser serves the command line and a persistent worker. The caller must finish with each slice before reusing its buffer.
- [#11](https://github.com/mithunramesh19/blood-multipart/pull/11) · [Why these two upload sizes?](figures/11.png) — The sizes exercise opposite sides of Starlette’s per-file spool limit. The larger upload also hashes eight times as many bytes.
- [#12](https://github.com/mithunramesh19/blood-multipart/pull/12) · [Call Blood inside Python](figures/12.png) — The in-process bridge passed all 235 completion and parity checks. Each event still crosses the language boundary.
- [#13](https://github.com/mithunramesh19/blood-multipart/pull/13) · [Swap the parser inside FastAPI](figures/13.png) — At 100 clients, 2 MiB throughput ratios were 0.99× and 1.04×. Small files with one client favored Python in both runs.
- [#14](https://github.com/mithunramesh19/blood-multipart/pull/14) · [Reverse the experiment order](figures/14.png) — The faster parser changed in 26 of 64 settings. A valid upload digest tells us nothing about text extraction.
- [#15](https://github.com/mithunramesh19/blood-multipart/pull/15) · [Where does FastAPI spend its time?](figures/15.png) — At 2 MiB, storage and endpoint work took 82–92% of measured time. Direct ASGI calls exclude network costs.
- [#16](https://github.com/mithunramesh19/blood-multipart/pull/16) · [Trade memory for shorter waits](figures/16.png) — Keeping files in memory finished sooner and added 9–12 MiB peak RSS. The process measurement includes the client.
- [#17](https://github.com/mithunramesh19/blood-multipart/pull/17) · [Start work before the upload ends](figures/17.png) — Markdown was available after 327,680 of 2,359,463 wire bytes. A failed request must discard all provisional work.
- [#18](https://github.com/mithunramesh19/blood-multipart/pull/18) · [Keep source coordinates through splitting](figures/18.png) — Character offsets remain stable across input read sizes. A boundary can split the evidence needed for one answer.
- [#19](https://github.com/mithunramesh19/blood-multipart/pull/19) · [Embed documents without a network call](figures/19.png) — A related passage outranked a distractor with normalized vectors. One pair provides little evidence about retrieval quality.
- [#20](https://github.com/mithunramesh19/blood-multipart/pull/20) · [When can the first search succeed?](figures/20.png) — Blood finished part one earlier. Python won both median search times. A private hit still depends on final upload validation.
- [#21](https://github.com/mithunramesh19/blood-multipart/pull/21) · [Profile each ingestion stage](figures/21.png) — Median chunking and slicing cost more than embedding. Appending a tuple leaves persistent index costs unmeasured.
- [#22](https://github.com/mithunramesh19/blood-multipart/pull/22) · [Test the per-file spill rule](figures/22.png) — Only the single 2 MiB file rolled at the default limit. This branch starts at #20. A sustained memory cap remains untested.
- [#23](https://github.com/mithunramesh19/blood-multipart/pull/23) · [Count time spent waiting for a slot](figures/23.png) — Four slots improved median previews but raised p95 from ~0.86 to ~1.4 s. Repeat with the faster scanner before choosing a worker count.
- [#24](https://github.com/mithunramesh19/blood-multipart/pull/24) · [Make Python a stronger baseline](figures/24.png) — The grouped matcher won 36 of 36 paired bursts with identical spans. The shared peak cannot isolate each implementation’s memory.
- [#25](https://github.com/mithunramesh19/blood-multipart/pull/25) · [Does the top hit contain the answer?](figures/25.png) — Two first hits found the file. The original scoring found one snippet. See #26 for the corrected wire-byte score of two snippets.
- [#26](https://github.com/mithunramesh19/blood-multipart/pull/26) · [Compare evidence across rankers](figures/26.png) — BM25 found support for 4/6 questions. Vectors and fusion found 2/6. A six-question sample cannot establish a general winner.
- [#28](https://github.com/mithunramesh19/blood-multipart/pull/28) · [Keep evidence across section breaks](figures/28.png) — On 96 held-out questions BM25 found support for 84 versus 79 fixed. The index grew by 666 passages. Retrieval alone cannot verify an answer.
- [#29](https://github.com/mithunramesh19/blood-multipart/pull/29) · [Time only verified answers](figures/29.png) — Both parsers got 15/24 exact. Blood won 15 of 30 paired successes. Nine misses per pass have no successful latency.
- [#30](https://github.com/mithunramesh19/blood-multipart/pull/30) · [Amortize the Python crossing](figures/30.png) — Batched Blood cut parsing and assembly from 4.83 to 1.57 ms. Two parts gained little. This clock excludes framework storage.
- [#31](https://github.com/mithunramesh19/blood-multipart/pull/31) · [Which native stage made answers faster?](figures/31.png) — The Blood splitter won all 30 paired successes with either parser. All paths scored 15/24. The UTF-32 copy also costs memory.
- [#32](https://github.com/mithunramesh19/blood-multipart/pull/32) · [How much is extra evidence worth?](figures/32.png) — Median reading and citation time rose from 85.5 to 254.7 ms. Three passages gained seven answers and lost two.
- [#33](https://github.com/mithunramesh19/blood-multipart/pull/33) · [Preserve each historical decision](figures/33.png) — 31 historical PRs gained repeatable checks alongside current CI. Snapshots check correctness. Timing still depends on the host.
- [#34](https://github.com/mithunramesh19/blood-multipart/pull/34) · [Can a mismatch start a new boundary?](figures/34.png) — All scanners held the same bytes for genuinely ambiguous prefixes. The fastest scanner varied with read size and boundary length.
- [#35](https://github.com/mithunramesh19/blood-multipart/pull/35) · [Release a false prefix earlier](figures/35.png) — Estimated bytes joined fell from 37,520 to 32 per 2 KiB upload. Late mismatches erased the gain. Throughput varied.
