# Native integration, Gradio and cancellation

[All review areas](README.md)

Check borrowed memory, backpressure, rollback and request-scoped cleanup.

## PR 41

**Test when borrowed upload views save memory or time**

[#40](https://github.com/mithunramesh19/blood-multipart/pull/40) → **[#41](https://github.com/mithunramesh19/blood-multipart/pull/41)** → [#42](https://github.com/mithunramesh19/blood-multipart/pull/42) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/41/files) · [`native/BORROW.md`](https://github.com/mithunramesh19/blood-multipart/blob/df1c5c08fa1f82b3d48e0aaca393cf195949da48/native/BORROW.md)

Use the offsets from [#30](https://github.com/mithunramesh19/blood-multipart/pull/30) to let a synchronous consumer hash a view into the upload buffer.

- [ ] **Decision.** Compare borrowed views with slices and distinguish traced Python allocations from native memory.
- [ ] **Open question.** What prevents a retained view from keeping an entire buffer alive after the callback returns?

## PR 42

**Challenge SQLite with a real local PostgreSQL full-text index**

[#41](https://github.com/mithunramesh19/blood-multipart/pull/41) → **[#42](https://github.com/mithunramesh19/blood-multipart/pull/42)** → [#43](https://github.com/mithunramesh19/blood-multipart/pull/43) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/42/files) · [`search/DATABASES.md`](https://github.com/mithunramesh19/blood-multipart/blob/3d842a326b163246ce408190f54fc1694f959f71/search/DATABASES.md)

Challenge the SQLite choice with PostgreSQL full-text search using identical pre-split passages.

- [ ] **Decision.** Compare loaders on each database. PostgreSQL cover-density ranking and SQLite BM25 score differently.
- [ ] **Open question.** Can the database cost be isolated with the same ranking method and concurrency?

## PR 43

**Test cancellation and backpressure with eight concurrent TCP uploads**

[#42](https://github.com/mithunramesh19/blood-multipart/pull/42) → **[#43](https://github.com/mithunramesh19/blood-multipart/pull/43)** → [#44](https://github.com/mithunramesh19/blood-multipart/pull/44) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/43/files) · [`native/STREAMS.md`](https://github.com/mithunramesh19/blood-multipart/blob/5031a8a349f31bea7c7444f4c31b4ecfaf4eaa48/native/STREAMS.md)

Add actual socket flow control and cancellation to the streaming comparison from [#37](https://github.com/mithunramesh19/blood-multipart/pull/37).

- [ ] **Decision.** Vary sender capacity and sink delay. Publish verified digests only after completion and discard interrupted work.
- [ ] **Open question.** Does the same guarantee hold for real temporary files and transactions? See [#47](https://github.com/mithunramesh19/blood-multipart/pull/47) and [#50](https://github.com/mithunramesh19/blood-multipart/pull/50).

## PR 44

**Replay 1,024 multipart uploads in two constrained Kubernetes pods**

[#43](https://github.com/mithunramesh19/blood-multipart/pull/43) → **[#44](https://github.com/mithunramesh19/blood-multipart/pull/44)** → [#45](https://github.com/mithunramesh19/blood-multipart/pull/45) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/44/files) · [`lab/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/8807712791f1ecfc33dbca804473fc9057735eca/lab/README.md)

Check whether the native bridge loads and handles cancellation in resource-limited Kubernetes pods.

- [ ] **Decision.** Run independent loopback workloads under one CPU and 128 MiB per pod. Separate local Docker smoke evidence from the full kind run.
- [ ] **Open question.** Does the Kubernetes artifact verify both pods and all 1,024 requests under the declared limits?

## PR 45

**Measure four Blood compiler profiles and catch a misleading speedup**

[#44](https://github.com/mithunramesh19/blood-multipart/pull/44) → **[#45](https://github.com/mithunramesh19/blood-multipart/pull/45)** → [#46](https://github.com/mithunramesh19/blood-multipart/pull/46) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/45/files) · [`native/COMPILER.md`](https://github.com/mithunramesh19/blood-multipart/blob/2547923a633484ef03ef809398db5eb4ea2b3c02/native/COMPILER.md)

Check whether compiler settings improve the bridge before changing build defaults.

- [ ] **Decision.** Compare isolated builds and binary identities. Identical libraries with different timings expose noise.
- [ ] **Open question.** Will a repeat on an isolated core justify trading release throughput for a smaller library?

## PR 46

**Substitute Blood inside Gradio’s actual upload endpoint**

[#45](https://github.com/mithunramesh19/blood-multipart/pull/45) → **[#46](https://github.com/mithunramesh19/blood-multipart/pull/46)** → [#47](https://github.com/mithunramesh19/blood-multipart/pull/47) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/46/files) · [`service/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/59371f3b914711cc9466116ccc716f9c531ee4e9/service/README.md)

Test the [#12](https://github.com/mithunramesh19/blood-multipart/pull/12) callback bridge in Gradio’s real upload handler, including file staging and size checks.

- [ ] **Decision.** Swap only the parser factory and retain read-size comparisons. Tiny reads can erase the gain.
- [ ] **Open question.** Can grouping reads help without breaking cancellation or file limits? See [#48](https://github.com/mithunramesh19/blood-multipart/pull/48) and [#50](https://github.com/mithunramesh19/blood-multipart/pull/50).

## PR 47

**Verify multipart replacement and rollback with independent database readers**

[#46](https://github.com/mithunramesh19/blood-multipart/pull/46) → **[#47](https://github.com/mithunramesh19/blood-multipart/pull/47)** → [#48](https://github.com/mithunramesh19/blood-multipart/pull/48) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/47/files) · [`search/PUBLISH.md`](https://github.com/mithunramesh19/blood-multipart/blob/59ab269199113780910d2831721a4ae29c13e20f/search/PUBLISH.md)

Test whether readers see only complete replacements during a streaming upload.

- [ ] **Decision.** Stage writes inside a transaction and verify visibility, rollback and retries through independent readers.
- [ ] **Open question.** Can a slow uploader hold the write lock long enough to block other clients?

## PR 48

**Group tiny Gradio reads after the direct parser swap regressed**

[#47](https://github.com/mithunramesh19/blood-multipart/pull/47) → **[#48](https://github.com/mithunramesh19/blood-multipart/pull/48)** → [#49](https://github.com/mithunramesh19/blood-multipart/pull/49) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/48/files) · [`service/COALESCE.md`](https://github.com/mithunramesh19/blood-multipart/blob/a9fd0c60ccd9b27e02b00cd9a67323dd255988c3/service/COALESCE.md)

Test whether grouping small Gradio reads addresses the regression in [#46](https://github.com/mithunramesh19/blood-multipart/pull/46).

- [ ] **Decision.** Include grouping time for both parsers. Both improve, so the common gain belongs to batching.
- [ ] **Open question.** How long can a slow client wait without a flush deadline, and who cleans up on disconnect?

## PR 49

**Run the multipart compatibility lab locally and through CI**

[#48](https://github.com/mithunramesh19/blood-multipart/pull/48) → **[#49](https://github.com/mithunramesh19/blood-multipart/pull/49)** → [#50](https://github.com/mithunramesh19/blood-multipart/pull/50) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/49/files) · [`lab/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/c4839b3476465342fc65705ce3d530593cedb092/lab/README.md)

Collect the native compatibility experiments into a repeatable local and CI workflow.

- [ ] **Decision.** Keep the database, Gradio and container checks distinct so individual failures can be diagnosed.
- [ ] **Open question.** Which checks ran on the available host, and which still require Docker or Kubernetes evidence?

## PR 50

**Clean up interrupted Gradio uploads without touching a concurrent request**

[#49](https://github.com/mithunramesh19/blood-multipart/pull/49) → **[#50](https://github.com/mithunramesh19/blood-multipart/pull/50)** → [#51](https://github.com/mithunramesh19/blood-multipart/pull/51) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/50/files) · [`service/DISCONNECT.md`](https://github.com/mithunramesh19/blood-multipart/blob/70bd5071c4bba349a05f829a8bc668f0a114afa3/service/DISCONNECT.md)

Close the interrupted-upload cleanup gap observed with both direct and grouped Gradio reads.

- [ ] **Decision.** Delete only files staged by the interrupted request. The local harness depends on a private Gradio list.
- [ ] **Open question.** How will a Gradio upgrade, a crash or cancellation after parsing affect cleanup?

## PR 51

**Measure the Blood parser swap over real Gradio HTTP uploads**

[#50](https://github.com/mithunramesh19/blood-multipart/pull/50) → **[#51](https://github.com/mithunramesh19/blood-multipart/pull/51)** → [#52](https://github.com/mithunramesh19/blood-multipart/pull/52) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/51/files) · [`service/LOOPBACK.md`](https://github.com/mithunramesh19/blood-multipart/blob/13a634bc6c61873e8be09cd19556c156a2e73664/service/LOOPBACK.md)

Check the Gradio parser comparison over real loopback HTTP after [#50](https://github.com/mithunramesh19/blood-multipart/pull/50).

- [ ] **Decision.** Verify actual server callbacks, file order and contents. Client chunks do not determine application read sizes.
- [ ] **Open question.** How much of the observed time belongs to the parser when server reads are held fixed? See [#52](https://github.com/mithunramesh19/blood-multipart/pull/52).

## PR 52

**Replay 96 Gradio read traces to isolate multipart CPU cost**

[#51](https://github.com/mithunramesh19/blood-multipart/pull/51) → **[#52](https://github.com/mithunramesh19/blood-multipart/pull/52)** → [#53](https://github.com/mithunramesh19/blood-multipart/pull/53) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/52/files) · [`service/REPLAY.md`](https://github.com/mithunramesh19/blood-multipart/blob/7b9a6e73a758f9a39a70fb39c5f7f49d6e11893d/service/REPLAY.md)

Replay the server traces from [#51](https://github.com/mithunramesh19/blood-multipart/pull/51) to isolate multipart CPU time from Gradio, storage and networking.

- [ ] **Decision.** Use matched read sequences and a synchronous digest sink. A sub-millisecond CPU saving may disappear in the full request.
- [ ] **Open question.** Do the captured traces cover enough real clients to justify a parser change?
