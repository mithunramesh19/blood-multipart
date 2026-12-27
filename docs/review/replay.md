# Replay, boundary scanning and indexing policy

[All review areas](README.md)

Find the pinned controls and the cases where a proposed optimization lost.

## PR 33

**Replay checks for 31 PRs and trace the decisions behind each experiment**

[#32](https://github.com/mithunramesh19/blood-multipart/pull/32) → **[#33](https://github.com/mithunramesh19/blood-multipart/pull/33)** → [#34](https://github.com/mithunramesh19/blood-multipart/pull/34) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/33/files) · [`ci/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/ffbd9eacc9a396f5ab90cb74d27aba7b7d2add02/ci/README.md)

Make earlier experiments reproducible even as the stack changes underneath them.

- [ ] **Decision.** Replay pinned source revisions and separate correctness checks from host-dependent timing.
- [ ] **Open question.** Do the pinned checks still represent the behavior reviewers rely on when the live branch changes?

## PR 34

**Test overlapping multipart delimiters and compare three Blood scanners**

[#33](https://github.com/mithunramesh19/blood-multipart/pull/33) → **[#34](https://github.com/mithunramesh19/blood-multipart/pull/34)** → [#35](https://github.com/mithunramesh19/blood-multipart/pull/35) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/34/files) · [`ci/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/d0fd47ce14855c1abb91f87364f985da29919fdc/ci/README.md)

Compare three Blood scanners when a read ends inside an overlapping boundary prefix.

- [ ] **Decision.** Require identical output and measure retained bytes across read widths and boundary lengths.
- [ ] **Open question.** Can any scanner release a false prefix sooner without losing a genuine partial match? See [#35](https://github.com/mithunramesh19/blood-multipart/pull/35).

## PR 35

**Measure how quickly Blood releases a rejected delimiter prefix**

[#34](https://github.com/mithunramesh19/blood-multipart/pull/34) → **[#35](https://github.com/mithunramesh19/blood-multipart/pull/35)** → [#36](https://github.com/mithunramesh19/blood-multipart/pull/36) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/35/files) · [`ci/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/ba07a81089d0b49dd2e97c9374ecb3449120be73/ci/README.md)

Separate a rejected prefix from the genuine ambiguity measured in [#34](https://github.com/mithunramesh19/blood-multipart/pull/34).

- [ ] **Decision.** Measure early and late mismatches separately. Fewer joined bytes alone do not justify replacing the default scanner.
- [ ] **Open question.** Is there a repeatable throughput benefit on representative uploads with late mismatches?

## PR 36

**Show what each of 34 multipart and retrieval experiments proved**

[#35](https://github.com/mithunramesh19/blood-multipart/pull/35) → **[#36](https://github.com/mithunramesh19/blood-multipart/pull/36)** → [#37](https://github.com/mithunramesh19/blood-multipart/pull/37) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/36/files) · [`docs/SHOW.md`](https://github.com/mithunramesh19/blood-multipart/blob/c5e0205699d2f37861b82e03a301ac2a2138388b/docs/SHOW.md)

Give reviewers a route from each experiment to the claim it tests, the recorded outcome and the next decision.

- [ ] **Decision.** Keep the 34 historical illustrations and pinned checks separate from the wider review checklist. Later experiments have their own branch links.
- [ ] **Open question.** Which findings survive the follow-ups, and can each claim be traced to a reproducible comparison?

## PR 37

**Compare Python and Blood streaming uploads under a 4 MiB payload budget**

[#36](https://github.com/mithunramesh19/blood-multipart/pull/36) → **[#37](https://github.com/mithunramesh19/blood-multipart/pull/37)** → [#38](https://github.com/mithunramesh19/blood-multipart/pull/38) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/37/files) · [`formats/PRESSURE.md`](https://github.com/mithunramesh19/blood-multipart/blob/75f76b0600ab7925fe21018cf459a12123f3e0ab/formats/PRESSURE.md)

Revisit [#16](https://github.com/mithunramesh19/blood-multipart/pull/16) and [#23](https://github.com/mithunramesh19/blood-multipart/pull/23) with a streaming digest sink and a fixed budget for retained payload.

- [ ] **Decision.** Use two threads as the control. The 4 MiB budget covers payload, while the 256 MiB address-space limit covers a different resource.
- [ ] **Open question.** Does the benefit survive socket backpressure and a slow consumer? See [#43](https://github.com/mithunramesh19/blood-multipart/pull/43).

## PR 38

**Test when refreshing SQLite beats a clean index with each splitter**

[#37](https://github.com/mithunramesh19/blood-multipart/pull/37) → **[#38](https://github.com/mithunramesh19/blood-multipart/pull/38)** → [#39](https://github.com/mithunramesh19/blood-multipart/pull/39) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/38/files) · [`search/REUSE.md`](https://github.com/mithunramesh19/blood-multipart/blob/0e860f2777d023eb2d42149478542e940bcd6474/search/REUSE.md)

Replace the insertion shortcut from [#21](https://github.com/mithunramesh19/blood-multipart/pull/21) with real SQLite writes and compare refresh against rebuilding.

- [ ] **Decision.** Separate unchanged text from edits. A faster splitter changes the cheaper policy for a one-volume edit.
- [ ] **Open question.** How do repeated snapshots and restores affect the choice across a whole session? See [#40](https://github.com/mithunramesh19/blood-multipart/pull/40).

## PR 39

**Route 192 new questions to one or three passages by BM25 lead**

[#38](https://github.com/mithunramesh19/blood-multipart/pull/38) → **[#39](https://github.com/mithunramesh19/blood-multipart/pull/39)** → [#40](https://github.com/mithunramesh19/blood-multipart/pull/40) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/39/files) · [`search/ADAPTIVE.md`](https://github.com/mithunramesh19/blood-multipart/blob/7aab9096dc69baa6291401defd31de598e78d188/search/ADAPTIVE.md)

Test a cheaper alternative to always reading three passages in [#32](https://github.com/mithunramesh19/blood-multipart/pull/32).

- [ ] **Decision.** Freeze the BM25 lead threshold on development questions and report answer changes separately from reader time.
- [ ] **Open question.** Will the savings persist on unfamiliar articles without increasing wrong answers?

## PR 40

**Skip identical snapshots and rebuild on edits after the refresh regression**

[#39](https://github.com/mithunramesh19/blood-multipart/pull/39) → **[#40](https://github.com/mithunramesh19/blood-multipart/pull/40)** → [#41](https://github.com/mithunramesh19/blood-multipart/pull/41) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/40/files) · [`search/POLICY.md`](https://github.com/mithunramesh19/blood-multipart/blob/cde2c1610229e32b76bd881b40322311de675bb1/search/POLICY.md)

Apply the result of [#38](https://github.com/mithunramesh19/blood-multipart/pull/38) by skipping identical snapshots and rebuilding changed content.

- [ ] **Decision.** Verify each step against a clean rebuild. Repeats drive the gain and swapping indexes can temporarily retain both.
- [ ] **Open question.** How much memory is needed during replacement when several readers still hold the old index?
