# SDK packaging, reuse and concurrency

[All review areas](README.md)

Check setup cost, cache reuse and the effect of scheduling on retries.

## PR 61

**Package an offline Blood parser, splitter and searchable index**

[#60](https://github.com/mithunramesh19/blood-multipart/pull/60) → **[#61](https://github.com/mithunramesh19/blood-multipart/pull/61)** → [#62](https://github.com/mithunramesh19/blood-multipart/pull/62) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/61/files) · [`sdk/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/6cc5e5368b0af2aac114fc6ceb977b7458d55ba9/sdk/README.md)

Package the parser, splitter, postings and search paths so callers can exercise them outside the repository.

- [ ] **Decision.** Test a clean Linux wheel with independently selectable components. Persist SQLite and keep it as the ranked default.
- [ ] **Open question.** Which platforms and persistence guarantees can the package support beyond the tested Linux configuration?

## PR 62

**Replay the Gradio pipeline on 48 new SQuADShifts articles**

[#61](https://github.com/mithunramesh19/blood-multipart/pull/61) → **[#62](https://github.com/mithunramesh19/blood-multipart/pull/62)** → [#63](https://github.com/mithunramesh19/blood-multipart/pull/63) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/62/files) · [`pipeline/UNSEEN.md`](https://github.com/mithunramesh19/blood-multipart/blob/f8d70cbb708faa1be2f03ec67fea527df3de0502/pipeline/UNSEEN.md)

Check whether [#55](https://github.com/mithunramesh19/blood-multipart/pull/55)’s cited-answer gain transfers to 48 new articles.

- [ ] **Decision.** Exclude overlapping articles and question IDs. Match predictions across all four arms and keep the 17 misses visible.
- [ ] **Open question.** Does the splitter still dominate when the index can be reused across requests?

## PR 63

**Reuse immutable SQLite snapshots across Linux workers**

[#62](https://github.com/mithunramesh19/blood-multipart/pull/62) → **[#63](https://github.com/mithunramesh19/blood-multipart/pull/63)** → [#64](https://github.com/mithunramesh19/blood-multipart/pull/64) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/63/files) · [`pipeline/CACHE.md`](https://github.com/mithunramesh19/blood-multipart/blob/9976e80f7e531802be4f1f93b237e183508e0627/pipeline/CACHE.md)

Avoid rebuilding identical SQLite indexes in every worker by publishing immutable snapshots.

- [ ] **Decision.** Use local Linux locks and atomic rename. A cache hit skips both splitters, so warm gains come from reuse.
- [ ] **Open question.** How should snapshots be evicted or recovered if a machine fails?

## PR 64

**Stress two Kubernetes readers with concurrent SDK uploads and a restart**

[#63](https://github.com/mithunramesh19/blood-multipart/pull/63) → **[#64](https://github.com/mithunramesh19/blood-multipart/pull/64)** → [#65](https://github.com/mithunramesh19/blood-multipart/pull/65) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/64/files) · [`pipeline/STRESS.md`](https://github.com/mithunramesh19/blood-multipart/blob/26b32f203c8c0032b9d7c3e6677b05abe9e3d5de/pipeline/STRESS.md)

Stress [#63](https://github.com/mithunramesh19/blood-multipart/pull/63) with two concurrent producers and replacement reader pods.

- [ ] **Decision.** Separate local and cluster evidence. Check pod identities, rebuild counts and citations across the restart.
- [ ] **Open question.** How much of tail latency comes from the retry interval and scheduling? See [#66](https://github.com/mithunramesh19/blood-multipart/pull/66).

## PR 65

**Verify the installed SDK on 48 new articles and investigate a slower build**

[#64](https://github.com/mithunramesh19/blood-multipart/pull/64) → **[#65](https://github.com/mithunramesh19/blood-multipart/pull/65)** → [#66](https://github.com/mithunramesh19/blood-multipart/pull/66) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/65/files) · [`sdk/PROFILE_WIKI.md`](https://github.com/mithunramesh19/blood-multipart/blob/8df66b89eb562cf9146123bd816386aa46a1cbea/sdk/PROFILE_WIKI.md)

Investigate the slower initial SDK build in 32 fresh processes on the same 48 articles.

- [ ] **Decision.** Compare encoding and inversion with the splitter and ranking fixed. Keep the lower-allocation prototype outside the wheel pending stronger evidence.
- [ ] **Open question.** Does the repeated build improvement justify the extra traced memory?

## PR 66

**Bound producer concurrency and halve the Kubernetes reader memory limit**

[#65](https://github.com/mithunramesh19/blood-multipart/pull/65) → **[#66](https://github.com/mithunramesh19/blood-multipart/pull/66)** → [#67](https://github.com/mithunramesh19/blood-multipart/pull/67) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/66/files) · [`pipeline/QUEUE.md`](https://github.com/mithunramesh19/blood-multipart/blob/6f0aa0161dfc21e2eadfdf12b00554d695f5ccba/pipeline/QUEUE.md)

Bound submissions before they reach the readers and test a lower Kubernetes memory limit.

- [ ] **Decision.** Compare both schedules with identical citations. Attribute fewer retries to admission control and keep local and cluster results separate.
- [ ] **Open question.** Will the queue still help when producers share readers or arrival rates are uneven?

## PR 67

**Test the native ranking crossover and adaptive reading on 192 additional questions**

[#66](https://github.com/mithunramesh19/blood-multipart/pull/66) → **[#67](https://github.com/mithunramesh19/blood-multipart/pull/67)** → [#68](https://github.com/mithunramesh19/blood-multipart/pull/68) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/67/files) · [`pipeline/ADDITIONAL.md`](https://github.com/mithunramesh19/blood-multipart/blob/06fb3c11089a7adc467da685f4feb451f0b137ca/pipeline/ADDITIONAL.md)

Retest [#60](https://github.com/mithunramesh19/blood-multipart/pull/60)’s ranking crossover with additional question IDs and check the routing rule from [#39](https://github.com/mithunramesh19/blood-multipart/pull/39) separately.

- [ ] **Decision.** Include setup time for ranking and report reader savings on their own. The articles are familiar and one wording repeats.
- [ ] **Open question.** How many unique queries does a snapshot receive before it changes in practice?

## PR 68

**Publish a durable Blood SDK snapshot and search by ID**

[#67](https://github.com/mithunramesh19/blood-multipart/pull/67) → **[#68](https://github.com/mithunramesh19/blood-multipart/pull/68)** → [#69](https://github.com/mithunramesh19/blood-multipart/pull/69) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/68/files) · [`sdk/STORE.md`](https://github.com/mithunramesh19/blood-multipart/blob/8ae8215d00bccc4665c75d2a50c5081f2678dd0e/sdk/STORE.md)

Turn [#63](https://github.com/mithunramesh19/blood-multipart/pull/63)’s local cache into an SDK store whose snapshots can be reopened by ID in another process.

- [ ] **Decision.** Use versioned identities in trusted Linux storage. Old cache entries require republishing and an ID conveys no permission.
- [ ] **Open question.** How will callers migrate stored data and restrict access to published snapshots?
