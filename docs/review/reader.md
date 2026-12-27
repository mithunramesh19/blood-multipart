# Reader errors, answer selection and timing

[All review areas](README.md)

Distinguish missing evidence, wrong spans and refusals before comparing time.

## PR 76

**Trace missed answers from Python and Blood retrieval to the winning span**

[#75](https://github.com/mithunramesh19/blood-multipart/pull/75) → **[#76](https://github.com/mithunramesh19/blood-multipart/pull/76)** → [#77](https://github.com/mithunramesh19/blood-multipart/pull/77) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/76/files) · [`pipeline/READER_TRACE.md`](https://github.com/mithunramesh19/blood-multipart/blob/2c12c37a1c50d9f8743c44b1284e4c578c1b16a8/pipeline/READER_TRACE.md)

Trace wrong answers through retrieval, token limits and span selection before changing the reader.

- [ ] **Decision.** Require matching Python and Blood evidence first. Keep the three passages, 30-token limit and tie rule fixed.
- [ ] **Open question.** Which misses could a different selection rule fix without changing retrieval?

## PR 77

**Freeze the Python control and test which questions the reader should decline**

[#76](https://github.com/mithunramesh19/blood-multipart/pull/76) → **[#77](https://github.com/mithunramesh19/blood-multipart/pull/77)** → [#78](https://github.com/mithunramesh19/blood-multipart/pull/78) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/77/files) · [`pipeline/READER_CASES.md`](https://github.com/mithunramesh19/blood-multipart/blob/0536748a70a6524d9530f2867a8076444b5ee936/pipeline/READER_CASES.md)

Freeze a control for evaluating whether the reader should decline an answer when evidence is absent.

- [ ] **Decision.** Separate answerable, human-labeled impossible and source-removed cases. Keep the archived [#75](https://github.com/mithunramesh19/blood-multipart/pull/75) reader and verify source bytes.
- [ ] **Open question.** Can the analysis distinguish an appropriate refusal from missing evidence on a familiar article?

## PR 78

**Compare raw, first-passage, margin and selective answers on Python and Blood**

[#77](https://github.com/mithunramesh19/blood-multipart/pull/77) → **[#78](https://github.com/mithunramesh19/blood-multipart/pull/78)** → [#79](https://github.com/mithunramesh19/blood-multipart/pull/79) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/78/files) · [`pipeline/READER_SELECTION.md`](https://github.com/mithunramesh19/blood-multipart/blob/3a2655d6a80eb0e37f399f175ce6418e4dba811a/pipeline/READER_SELECTION.md)

Compare three alternative selection policies against [#77](https://github.com/mithunramesh19/blood-multipart/pull/77) while holding retrieved evidence fixed.

- [ ] **Decision.** Keep the raw reader as default. Report wrong answers, correct spans and refusals separately for each group.
- [ ] **Open question.** How many correct answers does the selective rule sacrifice for every wrong answer avoided?

## PR 79

**Time new snapshots and repeat queries for Python and Blood with mirrored trials**

[#78](https://github.com/mithunramesh19/blood-multipart/pull/78) → **[#79](https://github.com/mithunramesh19/blood-multipart/pull/79)** · end of this stack · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/79/files) · [`pipeline/READER_TIMING.md`](https://github.com/mithunramesh19/blood-multipart/blob/9d5d2224d991568158850971476a9b08184f1f75/pipeline/READER_TIMING.md)

Time [#78](https://github.com/mithunramesh19/blood-multipart/pull/78)’s policies independently so shared inference in the quality run cannot distort latency.

- [ ] **Decision.** Separate fresh publication from warm ID queries, reverse run order and validate each output against the quality run.
- [ ] **Open question.** On the 32-case panel, do latency differences survive reversed order and equal coverage? Repeated trials reuse questions.
