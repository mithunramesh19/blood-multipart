# Passages, retrieval and citations

[All review areas](README.md)

Track the difference between a fast hit, supporting evidence and a correct cited answer.

## PR 18

**Split decoded documents into searchable passages with source offsets**

[#17](https://github.com/mithunramesh19/blood-multipart/pull/17) → **[#18](https://github.com/mithunramesh19/blood-multipart/pull/18)** → [#19](https://github.com/mithunramesh19/blood-multipart/pull/19) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/18/files) · [`search/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/560acc224841fd9cd99e08e95a300fee2afdf9f3/search/README.md)

Define the source offsets needed to connect retrieved passages back to uploaded documents.

- [ ] **Decision.** Keep character offsets stable across read sizes. Fixed boundaries can split supporting text.
- [ ] **Open question.** Do overlap and heading resets recover lost evidence at an acceptable index size? See [#28](https://github.com/mithunramesh19/blood-multipart/pull/28).

## PR 19

**Embed passages and queries locally with a pinned CPU model**

[#18](https://github.com/mithunramesh19/blood-multipart/pull/18) → **[#19](https://github.com/mithunramesh19/blood-multipart/pull/19)** → [#20](https://github.com/mithunramesh19/blood-multipart/pull/20) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/19/files) · [`search/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/48293db392cfbfc83463d4eee6756a1629779a8a/search/README.md)

Give [#20](https://github.com/mithunramesh19/blood-multipart/pull/20) a reproducible local embedding step shared by both upload paths.

- [ ] **Decision.** Pin the CPU model and normalize the vectors. A single related pair only checks basic behavior.
- [ ] **Open question.** How often does the nearest passage actually support the answer? See [#25](https://github.com/mithunramesh19/blood-multipart/pull/25).

## PR 20

**Measure time to the first verified vector search with Python and Blood**

[#19](https://github.com/mithunramesh19/blood-multipart/pull/19) → **[#20](https://github.com/mithunramesh19/blood-multipart/pull/20)** → [#21](https://github.com/mithunramesh19/blood-multipart/pull/21) and [#22](https://github.com/mithunramesh19/blood-multipart/pull/22) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/20/files) · [`search/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/7ad7942143a61ee326acbb4143637e72568c1ebc/search/README.md)

Connect upload, extraction and embeddings to measure when the first verified search result is available.

- [ ] **Decision.** Distinguish an early private hit from a result safe to publish. Faster first-part parsing did not win the median search clock.
- [ ] **Open question.** Which downstream stage explains the reversal? See [#21](https://github.com/mithunramesh19/blood-multipart/pull/21). The separate [#22](https://github.com/mithunramesh19/blood-multipart/pull/22) branch studies spooling.

## PR 21

**Measure chunking, embedding, insertion and query time separately**

[#20](https://github.com/mithunramesh19/blood-multipart/pull/20) → **[#21](https://github.com/mithunramesh19/blood-multipart/pull/21)** → [#23](https://github.com/mithunramesh19/blood-multipart/pull/23) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/21/files) · [`search/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/aa49219056846c2b1a354cd1d9f8a2f834b9c0b1/search/README.md)

Break down [#20](https://github.com/mithunramesh19/blood-multipart/pull/20) into splitting, embedding, insertion and query time to identify where native work could help.

- [ ] **Decision.** Use tuple insertion as a minimal baseline and isolate passage slicing. [#38](https://github.com/mithunramesh19/blood-multipart/pull/38) measures writes to an in-memory SQLite index.
- [ ] **Open question.** Does splitting remain the largest cost after switching to a real index?

## PR 22

**Measure memory when several files share a FastAPI request**

[#20](https://github.com/mithunramesh19/blood-multipart/pull/20) → **[#22](https://github.com/mithunramesh19/blood-multipart/pull/22)** · independent spooling study · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/22/files) · [`batches/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/4d6432c0031ed4cba9d275705a4b10b5a99b0a55/batches/README.md)

Branch from [#20](https://github.com/mithunramesh19/blood-multipart/pull/20) to test how FastAPI spools multiple files within one request, complementing [#16](https://github.com/mithunramesh19/blood-multipart/pull/16) across requests.

- [ ] **Decision.** Fix the total at 2 MiB and vary the file layout. Rollover applies per file and worker RSS excludes the client.
- [ ] **Open question.** What happens during sustained traffic under a hard memory limit? This branch is separate from [#21](https://github.com/mithunramesh19/blood-multipart/pull/21) and [#23](https://github.com/mithunramesh19/blood-multipart/pull/23).

## PR 23

**Compare queue delay and verified search under bounded upload concurrency**

[#21](https://github.com/mithunramesh19/blood-multipart/pull/21) → **[#23](https://github.com/mithunramesh19/blood-multipart/pull/23)** → [#24](https://github.com/mithunramesh19/blood-multipart/pull/24) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/23/files) · [`search/BURSTS.md`](https://github.com/mithunramesh19/blood-multipart/blob/7a788089679db79ccebe7abf10cc7bbff2303c01/search/BURSTS.md)

Test whether admitting more uploads improves verified search or just moves the wait into the worker.

- [ ] **Decision.** Measure queue delay and validated p95 separately from preview latency. Four slots helped previews but worsened the tail.
- [ ] **Open question.** Does [#24](https://github.com/mithunramesh19/blood-multipart/pull/24) change the preferred slot count under the same arrival pattern?

## PR 24

**Reduce chunking overhead by matching an entire passage at once**

[#23](https://github.com/mithunramesh19/blood-multipart/pull/23) → **[#24](https://github.com/mithunramesh19/blood-multipart/pull/24)** → [#25](https://github.com/mithunramesh19/blood-multipart/pull/25) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/24/files) · [`search/SCANNERS.md`](https://github.com/mithunramesh19/blood-multipart/blob/6f57a17ac29f6a36cbd8476849c8273b054dc863/search/SCANNERS.md)

Give the native splitter a stronger Python baseline by matching whole passages in one operation.

- [ ] **Decision.** Require identical source spans across paired bursts. A shared peak cannot isolate each implementation’s memory use.
- [ ] **Open question.** Could Unicode or unusually long passages change the speed or offsets?

## PR 25

**Check whether fast retrieval actually finds supporting documentation**

[#24](https://github.com/mithunramesh19/blood-multipart/pull/24) → **[#25](https://github.com/mithunramesh19/blood-multipart/pull/25)** → [#26](https://github.com/mithunramesh19/blood-multipart/pull/26) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/25/files) · [`search/QUALITY.md`](https://github.com/mithunramesh19/blood-multipart/blob/031703ae3b845fe74cccdaea868efe3a7b2776bc/search/QUALITY.md)

Check whether fast search finds supporting text rather than merely the right file.

- [ ] **Decision.** Score the returned snippet against the source. Use the corrected wire-byte count in [#26](https://github.com/mithunramesh19/blood-multipart/pull/26) when interpreting this run.
- [ ] **Open question.** Does each credited snippet contain the full evidence after mapping offsets back to the input?

## PR 26

**Compare BM25, vector search and rank fusion on supporting passages**

[#25](https://github.com/mithunramesh19/blood-multipart/pull/25) → **[#26](https://github.com/mithunramesh19/blood-multipart/pull/26)** → [#28](https://github.com/mithunramesh19/blood-multipart/pull/28) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/26/files) · [`search/QUALITY.md`](https://github.com/mithunramesh19/blood-multipart/blob/e862c43b50eb9f7e28a37562b13222e0f710f9df/search/QUALITY.md)

Correct [#25](https://github.com/mithunramesh19/blood-multipart/pull/25)’s evidence count and compare BM25, vectors and rank fusion on the same passages.

- [ ] **Decision.** Use source bytes to verify support and keep the six-question result exploratory.
- [ ] **Open question.** Does the lexical advantage persist on held-out questions and different passage boundaries? See [#28](https://github.com/mithunramesh19/blood-multipart/pull/28).

## PR 28

**Freeze 192 SQuAD questions and compare overlap and heading boundaries**

[#26](https://github.com/mithunramesh19/blood-multipart/pull/26) → **[#28](https://github.com/mithunramesh19/blood-multipart/pull/28)** → [#29](https://github.com/mithunramesh19/blood-multipart/pull/29) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/28/files) · [`search/HELDOUT.md`](https://github.com/mithunramesh19/blood-multipart/blob/57720452008c9fddd3f4bf7a9b0fb369f1b1a972/search/HELDOUT.md)

Replace the six-question comparison with a frozen development and held-out split for testing passage boundaries.

- [ ] **Decision.** Keep the 96 held-out questions separate and report the extra 666 passages alongside evidence coverage.
- [ ] **Open question.** Do the additional hits yield correct cited answers after inference? See [#29](https://github.com/mithunramesh19/blood-multipart/pull/29).

## PR 29

**Time the first exact answer with an independently checked source citation**

[#28](https://github.com/mithunramesh19/blood-multipart/pull/28) → **[#29](https://github.com/mithunramesh19/blood-multipart/pull/29)** → [#30](https://github.com/mithunramesh19/blood-multipart/pull/30) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/29/files) · [`search/ANSWERS.md`](https://github.com/mithunramesh19/blood-multipart/blob/820894f713b202a57440cfdc53f012371d25debb/search/ANSWERS.md)

Extend [#28](https://github.com/mithunramesh19/blood-multipart/pull/28) from retrieving evidence to returning an exact answer with a verified source citation.

- [ ] **Decision.** Count misses in accuracy and compare latency only for paired successes. Keep the successful denominator visible.
- [ ] **Open question.** What explains the nine misses per pass, and does more context help? See [#32](https://github.com/mithunramesh19/blood-multipart/pull/32).

## PR 30

**Batch up to 32 Blood multipart events per Python crossing**

[#29](https://github.com/mithunramesh19/blood-multipart/pull/29) → **[#30](https://github.com/mithunramesh19/blood-multipart/pull/30)** → [#31](https://github.com/mithunramesh19/blood-multipart/pull/31) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/30/files) · [`native/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/65624a3a1c4a7a83d6432e076694146db08757a0/native/README.md)

Reduce the number of Python calls needed to consume multipart events from [#12](https://github.com/mithunramesh19/blood-multipart/pull/12).

- [ ] **Decision.** Batch up to 32 events per crossing while preserving order. The large gain applies to many parts and excludes storage.
- [ ] **Open question.** What is the cost for short requests and partially filled batches?

## PR 31

**Speed up verified answers with a Blood passage scanner and isolate the gain**

[#30](https://github.com/mithunramesh19/blood-multipart/pull/30) → **[#31](https://github.com/mithunramesh19/blood-multipart/pull/31)** → [#32](https://github.com/mithunramesh19/blood-multipart/pull/32) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/31/files) · [`search/SPLITTER.md`](https://github.com/mithunramesh19/blood-multipart/blob/3fb3739edf3c71e6d58876244dfb5809274777aa/search/SPLITTER.md)

Identify whether the parser or the passage scanner accounts for faster cited answers in [#29](https://github.com/mithunramesh19/blood-multipart/pull/29).

- [ ] **Decision.** Cross both parsers with both splitters and require matching offsets. Native scanning adds a UTF-32 copy.
- [ ] **Open question.** Does the latency gain justify the extra memory for larger or concurrent inputs?

## PR 32

**Measure the accuracy and inference cost of reading three passages instead of one**

[#31](https://github.com/mithunramesh19/blood-multipart/pull/31) → **[#32](https://github.com/mithunramesh19/blood-multipart/pull/32)** → [#33](https://github.com/mithunramesh19/blood-multipart/pull/33) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/32/files) · [`search/ANSWERS.md`](https://github.com/mithunramesh19/blood-multipart/blob/18dc8289ca96813d5f7dd3139e9286fead2324a3/search/ANSWERS.md)

Test whether reading three passages recovers enough answers to justify the additional inference after [#31](https://github.com/mithunramesh19/blood-multipart/pull/31).

- [ ] **Decision.** Count answers gained and lost separately. Measure reading and citation time apart from ingestion.
- [ ] **Open question.** Can a cheaper routing rule retain the useful extra answers? See [#39](https://github.com/mithunramesh19/blood-multipart/pull/39).
