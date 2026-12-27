# Snapshot services, memory pressure and recovery

[All review areas](README.md)

Verify publication, restart behavior and the evidence required for memory pressure.

## PR 69

**Upload documents once and query another reader by snapshot ID**

[#68](https://github.com/mithunramesh19/blood-multipart/pull/68) → **[#69](https://github.com/mithunramesh19/blood-multipart/pull/69)** → [#70](https://github.com/mithunramesh19/blood-multipart/pull/70) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/69/files) · [`pipeline/SNAPSHOTS.md`](https://github.com/mithunramesh19/blood-multipart/blob/c59f3b852835989428b2f9f1fe6c3283e9c08dc0/pipeline/SNAPSHOTS.md)

Expose [#68](https://github.com/mithunramesh19/blood-multipart/pull/68) through private publication and query endpoints so a second reader can answer without another upload.

- [ ] **Decision.** Keep the existing /answer route. Run splitting during publication and reopen SQLite for ID queries.
- [ ] **Open question.** How will the service authorize access if readers become reachable beyond the trusted network?

## PR 70

**Check shared snapshot IDs under measured Kubernetes memory pressure**

[#69](https://github.com/mithunramesh19/blood-multipart/pull/69) → **[#70](https://github.com/mithunramesh19/blood-multipart/pull/70)** → [#71](https://github.com/mithunramesh19/blood-multipart/pull/71) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/70/files) · [`pipeline/RECLAIM.md`](https://github.com/mithunramesh19/blood-multipart/blob/7cce50bb42561aade07292dfe9c7cf84f97c31f6/pipeline/RECLAIM.md)

Verify that both readers reuse shared IDs after replacement while the system actually reclaims memory.

- [ ] **Decision.** Require cgroup evidence of reclaim and reject runs with OOM events. The pressure process consumes CPU and storage too.
- [ ] **Open question.** Can the setup reach the intended pressure without losing a reader before timing begins? See [#74](https://github.com/mithunramesh19/blood-multipart/pull/74).

## PR 71

**Ship runnable examples and documentation inside the Linux SDK wheel**

[#70](https://github.com/mithunramesh19/blood-multipart/pull/70) → **[#71](https://github.com/mithunramesh19/blood-multipart/pull/71)** → [#72](https://github.com/mithunramesh19/blood-multipart/pull/72) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/71/files) · [`sdk/PACKAGE.md`](https://github.com/mithunramesh19/blood-multipart/blob/860e4513bed8ab56ebae527aaef969f71337714d/sdk/PACKAGE.md)

Make [#61](https://github.com/mithunramesh19/blood-multipart/pull/61) and [#69](https://github.com/mithunramesh19/blood-multipart/pull/69) usable from a clean wheel installation with packaged examples and documentation.

- [ ] **Decision.** Exercise the examples outside the checkout. The wheel includes native libraries while the model and private service remain separate.
- [ ] **Open question.** Can a fresh user distinguish offline search prerequisites from remote reader requirements?

## PR 72

**Reject invalid questions before publishing and test reader failure recovery**

[#71](https://github.com/mithunramesh19/blood-multipart/pull/71) → **[#72](https://github.com/mithunramesh19/blood-multipart/pull/72)** → [#73](https://github.com/mithunramesh19/blood-multipart/pull/73) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/72/files) · [`pipeline/SNAPSHOTS.md`](https://github.com/mithunramesh19/blood-multipart/blob/15728a5248bf2a82392ded8f42222cb4d6afdc70/pipeline/SNAPSHOTS.md)

Prevent invalid legacy requests from publishing snapshots and make failure reports safe for callers.

- [ ] **Decision.** Validate before writing, distinguish bad input from backend faults and reject inconsistent replay identities.
- [ ] **Open question.** After a storage or inference fault, can a valid request succeed without an unintended index left behind?

## PR 73

**Release the upload slot before replying to the next browser request**

[#72](https://github.com/mithunramesh19/blood-multipart/pull/72) → **[#73](https://github.com/mithunramesh19/blood-multipart/pull/73)** → [#74](https://github.com/mithunramesh19/blood-multipart/pull/74) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/73/files) · [`server.py`](https://github.com/mithunramesh19/blood-multipart/blob/5c73a2a1508c5f217e042eb9b7097bf23d87e094/server.py)

Fix a false busy response in the browser demo when a completed upload still has a reply in flight.

- [ ] **Decision.** Release the exclusive comparison slot before sending the response while keeping measurement exclusive.
- [ ] **Open question.** Does a delayed reply allow a new validation result without permitting two simultaneous comparisons?

## PR 74

**Bound pressure-file writeback while keeping the reader limit fixed**

[#73](https://github.com/mithunramesh19/blood-multipart/pull/73) → **[#74](https://github.com/mithunramesh19/blood-multipart/pull/74)** → [#75](https://github.com/mithunramesh19/blood-multipart/pull/75) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/74/files) · [`pipeline/RECLAIM.md`](https://github.com/mithunramesh19/blood-multipart/blob/6e262c379089fd9b9a44f5197be6d64c3f8abdc5/pipeline/RECLAIM.md)

Change only the pressure-file setup in [#70](https://github.com/mithunramesh19/blood-multipart/pull/70) to investigate an early reader loss.

- [ ] **Decision.** Flush every 8 MiB and abort on writeback failure. Keep the 248 MiB file, 320 MiB limit and reclaim checks fixed.
- [ ] **Open question.** Does the run reach readiness and show reclaim without OOM events? The original cause remains uncertain.

## PR 75

**Identify changed answer spans in both restart benchmarks**

[#74](https://github.com/mithunramesh19/blood-multipart/pull/74) → **[#75](https://github.com/mithunramesh19/blood-multipart/pull/75)** → [#76](https://github.com/mithunramesh19/blood-multipart/pull/76) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/75/files) · [`pipeline/STRESS.md`](https://github.com/mithunramesh19/blood-multipart/blob/f00ed29a86ae8d98d7140733dd34a565e0649ca1/pipeline/STRESS.md)

Make a changed answer in either restart benchmark traceable to the original question and source spans.

- [ ] **Decision.** Retain strict prediction equality and report the phase, engine, producer, route and spans without answer text.
- [ ] **Open question.** Can a reviewer reproduce the divergent prediction and isolate the stage that changed it?
