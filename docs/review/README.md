# Blood multipart review guide

Start with the decision you want to evaluate. Each checklist links the PR, its immediate base, any branches built directly on it and the source revision used for this review. Boxes are open for human review. The evidence and reproduction steps live in the linked PRs.

## How the branches fit together

- [The merged #1 checklist](https://github.com/mithunramesh19/blood-multipart/blob/ee826f0c993abeac961befcf200c00c8b75a3bcf/parity/DECISIONS.md) defines the reference checks. [#2](https://github.com/mithunramesh19/blood-multipart/pull/2) supplies the Blood reader. [#3](https://github.com/mithunramesh19/blood-multipart/pull/3) starts from an integration commit combining the [#2](https://github.com/mithunramesh19/blood-multipart/pull/2) reader with an earlier revision of [#1](https://github.com/mithunramesh19/blood-multipart/pull/1).
- [#20](https://github.com/mithunramesh19/blood-multipart/pull/20) has two children. [#21](https://github.com/mithunramesh19/blood-multipart/pull/21) continues toward search and citation quality. [#22](https://github.com/mithunramesh19/blood-multipart/pull/22) studies per-file spooling separately. [#23](https://github.com/mithunramesh19/blood-multipart/pull/23) follows [#21](https://github.com/mithunramesh19/blood-multipart/pull/21).
- [#27](https://github.com/mithunramesh19/blood-multipart/issues/27) is an issue. [#28](https://github.com/mithunramesh19/blood-multipart/pull/28) follows [#26](https://github.com/mithunramesh19/blood-multipart/pull/26). [#36](https://github.com/mithunramesh19/blood-multipart/pull/36) holds this guide and the [historical visual walkthrough](../SHOW.md). Later branches are linked at their own revisions.

## Which claim are you reviewing?

| Review area | First PR | Last PR | What to look for |
| --- | --- | --- | --- |
| [Streaming uploads and worker performance](uploads.md) | [#2](https://github.com/mithunramesh19/blood-multipart/pull/2) | [#10](https://github.com/mithunramesh19/blood-multipart/pull/10) | Distinguish CLI startup, file count and transport delays. |
| [FastAPI, temporary files and ingestion](framework.md) | [#11](https://github.com/mithunramesh19/blood-multipart/pull/11) | [#17](https://github.com/mithunramesh19/blood-multipart/pull/17) | Identify the cost of rolling files to disk and the point where extraction can start. |
| [Passages, retrieval and citations](search.md) | [#18](https://github.com/mithunramesh19/blood-multipart/pull/18) | [#32](https://github.com/mithunramesh19/blood-multipart/pull/32) | Track the difference between a fast hit, supporting evidence and a correct cited answer. |
| [Replay, boundary scanning and indexing policy](replay.md) | [#33](https://github.com/mithunramesh19/blood-multipart/pull/33) | [#40](https://github.com/mithunramesh19/blood-multipart/pull/40) | Find the pinned controls and the cases where a proposed optimization lost. |
| [Native integration, Gradio and cancellation](integration.md) | [#41](https://github.com/mithunramesh19/blood-multipart/pull/41) | [#52](https://github.com/mithunramesh19/blood-multipart/pull/52) | Check borrowed memory, backpressure, rollback and request-scoped cleanup. |
| [HTTP workers, postings and ranking](ranking.md) | [#53](https://github.com/mithunramesh19/blood-multipart/pull/53) | [#60](https://github.com/mithunramesh19/blood-multipart/pull/60) | Separate splitter savings from parser and ranking costs. |
| [SDK packaging, reuse and concurrency](sdk.md) | [#61](https://github.com/mithunramesh19/blood-multipart/pull/61) | [#68](https://github.com/mithunramesh19/blood-multipart/pull/68) | Check setup cost, cache reuse and the effect of scheduling on retries. |
| [Snapshot services, memory pressure and recovery](snapshots.md) | [#69](https://github.com/mithunramesh19/blood-multipart/pull/69) | [#75](https://github.com/mithunramesh19/blood-multipart/pull/75) | Verify publication, restart behavior and the evidence required for memory pressure. |
| [Reader errors, answer selection and timing](reader.md) | [#76](https://github.com/mithunramesh19/blood-multipart/pull/76) | [#79](https://github.com/mithunramesh19/blood-multipart/pull/79) | Distinguish missing evidence, wrong spans and refusals before comparing time. |
