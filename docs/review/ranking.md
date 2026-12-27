# HTTP workers, postings and ranking

[All review areas](README.md)

Separate splitter savings from parser and ranking costs.

## PR 53

**Serve BM25 retrieval and verified local AI citations over HTTP**

[#52](https://github.com/mithunramesh19/blood-multipart/pull/52) → **[#53](https://github.com/mithunramesh19/blood-multipart/pull/53)** → [#54](https://github.com/mithunramesh19/blood-multipart/pull/54) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/53/files) · [`pipeline/WORKER.md`](https://github.com/mithunramesh19/blood-multipart/blob/8d5e21d6cd09c9b1332b6dad42ceb79daf842b22/pipeline/WORKER.md)

Expose splitting, SQLite retrieval and cited answers through an HTTP worker for [#55](https://github.com/mithunramesh19/blood-multipart/pull/55).

- [ ] **Decision.** Compare the same reader and ranked passages with different splitters. Check exact answers separately from valid citations.
- [ ] **Open question.** How much of the split-time saving remains once uploads and network transfer are included?

## PR 54

**Build a native Blood inverted index and test two compiler profiles**

[#53](https://github.com/mithunramesh19/blood-multipart/pull/53) → **[#54](https://github.com/mithunramesh19/blood-multipart/pull/54)** → [#55](https://github.com/mithunramesh19/blood-multipart/pull/55) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/54/files) · [`postings/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/9389ebd2edd90b66f26341440e0c321c021de006/postings/README.md)

Build native term-to-passage lists so [#57](https://github.com/mithunramesh19/blood-multipart/pull/57) can test a candidate filter before ranked search.

- [ ] **Decision.** Time the native inversion kernel separately from shared Python tokenization. The output is unranked.
- [ ] **Open question.** Is the extra index worthwhile once encoding, construction and ranked search all count?

## PR 55

**Connect Gradio uploads to a separate HTTP indexing and AI worker**

[#54](https://github.com/mithunramesh19/blood-multipart/pull/54) → **[#55](https://github.com/mithunramesh19/blood-multipart/pull/55)** → [#56](https://github.com/mithunramesh19/blood-multipart/pull/56) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/55/files) · [`pipeline/GATEWAY.md`](https://github.com/mithunramesh19/blood-multipart/blob/12fcf26c9b935fb7939b243dff2f1512896363cf/pipeline/GATEWAY.md)

Connect Gradio uploads to the [#53](https://github.com/mithunramesh19/blood-multipart/pull/53) worker and isolate the parser and splitter contributions.

- [ ] **Decision.** Cross both parser choices with both splitters. Count every miss and compare successful latency on matching questions.
- [ ] **Open question.** Do the same citations and timing pattern survive a real inter-pod hop? See [#56](https://github.com/mithunramesh19/blood-multipart/pull/56).

## PR 56

**Run Gradio and the retrieval worker across Kubernetes pods**

[#55](https://github.com/mithunramesh19/blood-multipart/pull/55) → **[#56](https://github.com/mithunramesh19/blood-multipart/pull/56)** → [#57](https://github.com/mithunramesh19/blood-multipart/pull/57) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/56/files) · [`pipeline/CLUSTER.md`](https://github.com/mithunramesh19/blood-multipart/blob/4d53267ecf9deda14980b90e2a4b9f54b6eb4045/pipeline/CLUSTER.md)

Move [#55](https://github.com/mithunramesh19/blood-multipart/pull/55) across a Kubernetes Service so the gateway and reader run in different pods.

- [ ] **Decision.** Keep Gradio inside the driver Job and compare the worker output with [#55](https://github.com/mithunramesh19/blood-multipart/pull/55). Separate container smoke tests from cluster evidence.
- [ ] **Open question.** Do the 96 cluster requests preserve citations, and what remains untested with concurrent tenants?

## PR 57

**Test whether native postings improve the worker’s BM25 search**

[#56](https://github.com/mithunramesh19/blood-multipart/pull/56) → **[#57](https://github.com/mithunramesh19/blood-multipart/pull/57)** → [#58](https://github.com/mithunramesh19/blood-multipart/pull/58) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/57/files) · [`postings/CANDIDATES.md`](https://github.com/mithunramesh19/blood-multipart/blob/b8bad50d0126acdfe8eb17de03e98aadf40dcf7d/postings/CANDIDATES.md)

Test whether [#54](https://github.com/mithunramesh19/blood-multipart/pull/54) can reduce the work SQLite performs before BM25 ranking.

- [ ] **Decision.** Keep direct FTS5 as the control. Common terms admit nearly every passage and exact terms can miss stems.
- [ ] **Open question.** Would filtering only rare terms save enough work without losing evidence? See [#58](https://github.com/mithunramesh19/blood-multipart/pull/58).

## PR 58

**Test a rare-term filter and report the evidence it loses**

[#57](https://github.com/mithunramesh19/blood-multipart/pull/57) → **[#58](https://github.com/mithunramesh19/blood-multipart/pull/58)** → [#59](https://github.com/mithunramesh19/blood-multipart/pull/59) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/58/files) · [`postings/RARE.md`](https://github.com/mithunramesh19/blood-multipart/blob/9bb99757de38d28518a1d0d8cd187fec8affcdee/postings/RARE.md)

Narrow [#57](https://github.com/mithunramesh19/blood-multipart/pull/57)’s candidate lists by selecting rare terms and measure the resulting evidence loss.

- [ ] **Decision.** Keep direct retrieval as the default. Faster queries came with fewer supported top-three results.
- [ ] **Open question.** Which questions lost support and could a fallback recover them without erasing the saving?

## PR 59

**Build word IDs and deduplicate terms in Blood**

[#58](https://github.com/mithunramesh19/blood-multipart/pull/58) → **[#59](https://github.com/mithunramesh19/blood-multipart/pull/59)** → [#60](https://github.com/mithunramesh19/blood-multipart/pull/60) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/59/files) · [`postings/ENCODING.md`](https://github.com/mithunramesh19/blood-multipart/blob/68ef35bd2224b45a1affdc14cfd2083a71171d2b/postings/ENCODING.md)

Move word-ID assignment and deduplication into Blood to reduce the shared setup cost seen in [#54](https://github.com/mithunramesh19/blood-multipart/pull/54).

- [ ] **Decision.** Keep Unicode normalization in Python and require identical vocabulary order and postings. Peak process memory increases.
- [ ] **Open question.** Does reuse amortize the memory and construction costs on realistic collections?

## PR 60

**Score Porter postings in Blood and measure when reuse pays**

[#59](https://github.com/mithunramesh19/blood-multipart/pull/59) → **[#60](https://github.com/mithunramesh19/blood-multipart/pull/60)** → [#61](https://github.com/mithunramesh19/blood-multipart/pull/61) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/60/files) · [`postings/RANK.md`](https://github.com/mithunramesh19/blood-multipart/blob/88d45cc8d8380dd4bb138b8d818d364e7c1c0b90/postings/RANK.md)

Test native BM25 scoring with the cost of constructing a reusable snapshot included.

- [ ] **Decision.** Retain SQLite as the default. The native path won at 192 queries, but that workload repeats the same 96 questions.
- [ ] **Open question.** Does the crossover survive distinct queries and the installed package? See [#67](https://github.com/mithunramesh19/blood-multipart/pull/67).
