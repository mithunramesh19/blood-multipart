# Streaming uploads and worker performance

[All review areas](README.md)

Distinguish CLI startup, file count and transport delays.

## PR 2

**Stream multipart file bytes through Blood**

`main` → **[#2](https://github.com/mithunramesh19/blood-multipart/pull/2)** · reader used by the integration branch · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/2/files) · [`PARSER.md`](https://github.com/mithunramesh19/blood-multipart/blob/a61b2d5082a55aecbf9288c2edd53d14f04e532e/PARSER.md)

Implement a streaming Blood reader for downstream workers. [#1](https://github.com/mithunramesh19/blood-multipart/pull/1) checks its payload bytes and completion signals.

- [ ] **Decision.** Keep unresolved bytes between reads and expose part events. Raw mode joins files, so callers needing boundaries must use events.
- [ ] **Open question.** Will eight headers of up to 4,224 bytes cover real clients, and can every sink discard partial output on failure?

## PR 3

**Verify file contents before measuring time and memory**

[`integration/verified`](https://github.com/mithunramesh19/blood-multipart/commit/00961a2bdd162fcafcf83266bb661d4dde775cef) → **[#3](https://github.com/mithunramesh19/blood-multipart/pull/3)** → [#4](https://github.com/mithunramesh19/blood-multipart/pull/4) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/3/files) · [`bench.py`](https://github.com/mithunramesh19/blood-multipart/blob/9d7f3e2a8ff7b5b743451bb293748d12a31b20e0/bench.py)

Establish a baseline for [#4](https://github.com/mithunramesh19/blood-multipart/pull/4) by checking extracted file contents before comparing CLI time and memory.

- [ ] **Decision.** Count startup and imports in the fresh-process clock. Keep the 64 MiB result separate from resident service latency.
- [ ] **Open question.** How much of the difference survives with warm workers as in [#5](https://github.com/mithunramesh19/blood-multipart/pull/5)?

## PR 4

**Compare both parsers with one browser upload**

[#3](https://github.com/mithunramesh19/blood-multipart/pull/3) → **[#4](https://github.com/mithunramesh19/blood-multipart/pull/4)** → [#5](https://github.com/mithunramesh19/blood-multipart/pull/5) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/4/files) · [`server.py`](https://github.com/mithunramesh19/blood-multipart/blob/e0dd70d27c80c08aaee3c3f013171328cb019c12/server.py)

Make [#3](https://github.com/mithunramesh19/blood-multipart/pull/3) reproducible from a browser by feeding both parsers the same captured upload.

- [ ] **Decision.** Time transfer separately and stage the input for replay. A 128 MiB file can require roughly twice that space.
- [ ] **Open question.** How should the demo handle insufficient temporary space or an interrupted upload?

## PR 5

**Keep both upload workers running between requests**

[#4](https://github.com/mithunramesh19/blood-multipart/pull/4) → **[#5](https://github.com/mithunramesh19/blood-multipart/pull/5)** → [#6](https://github.com/mithunramesh19/blood-multipart/pull/6) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/5/files) · [`main.blood`](https://github.com/mithunramesh19/blood-multipart/blob/a96ebe345b4227b9b3d75e811d4b6ace9b905360/main.blood)

Remove process startup from repeated requests so [#6](https://github.com/mithunramesh19/blood-multipart/pull/6) can measure worker throughput.

- [ ] **Decision.** Keep processes warm but initialize parser state per connection. Length checks alone miss same-size corruption.
- [ ] **Open question.** Should the worker comparison require a digest before counting a request as successful?

## PR 6

**Measure upload latency and throughput with four workers per parser**

[#5](https://github.com/mithunramesh19/blood-multipart/pull/5) → **[#6](https://github.com/mithunramesh19/blood-multipart/pull/6)** → [#7](https://github.com/mithunramesh19/blood-multipart/pull/7) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/6/files) · [`results/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/42b0a340a996a8668246fd6753744e473fb1269a/results/README.md)

Test whether [#5](https://github.com/mithunramesh19/blood-multipart/pull/5) scales under concurrent clients with four workers per parser.

- [ ] **Decision.** Report throughput alongside latency. File count and content vary together, so [#8](https://github.com/mithunramesh19/blood-multipart/pull/8) holds the payload constant.
- [ ] **Open question.** Do the ratios survive when only the number of parts changes?

## PR 7

**Explore concurrent uploads in the browser**

[#6](https://github.com/mithunramesh19/blood-multipart/pull/6) → **[#7](https://github.com/mithunramesh19/blood-multipart/pull/7)** → [#8](https://github.com/mithunramesh19/blood-multipart/pull/8) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/7/files) · [`server.py`](https://github.com/mithunramesh19/blood-multipart/blob/d06eb35fd398b8579070d27da35796f63025d39c/server.py)

Let reviewers inspect [#6](https://github.com/mithunramesh19/blood-multipart/pull/6) under load and see whether throughput comes at the expense of tail latency or memory.

- [ ] **Decision.** Show saved heatmaps alongside a single live run to avoid competing measurements.
- [ ] **Open question.** Can a reviewer tell which data came from the current machine and which came from the saved run?

## PR 8

**Measure what changes when the same payload spans more files**

[#7](https://github.com/mithunramesh19/blood-multipart/pull/7) → **[#8](https://github.com/mithunramesh19/blood-multipart/pull/8)** → [#9](https://github.com/mithunramesh19/blood-multipart/pull/9) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/8/files) · [`results/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/0fc08d91023e162ed2ce72d5c99d5a178ee04b19/results/README.md)

Resolve the file-count ambiguity in [#6](https://github.com/mithunramesh19/blood-multipart/pull/6) by dividing the same payload across different numbers of parts.

- [ ] **Decision.** Hold file bytes fixed and account for framing when interpreting the result. More parts still add headers.
- [ ] **Open question.** Does the trend persist when throughput is calculated against total wire bytes?

## PR 9

**Investigate long waits with a sender-side TCP switch**

[#8](https://github.com/mithunramesh19/blood-multipart/pull/8) → **[#9](https://github.com/mithunramesh19/blood-multipart/pull/9)** → [#10](https://github.com/mithunramesh19/blood-multipart/pull/10) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/9/files) · [`results/README.md`](https://github.com/mithunramesh19/blood-multipart/blob/83e030ceb472626f3f35281ad450528f37d8a8d1/results/README.md)

Investigate long waits in [#8](https://github.com/mithunramesh19/blood-multipart/pull/8) before attributing them to multipart parsing.

- [ ] **Decision.** Change the sender TCP setting and count waits of at least 40 ms alongside p99. Keep both repetitions visible.
- [ ] **Open question.** Do the stalls recur with different hosts or packet sizes?

## PR 10

**Use the multipart parser without pulling in an HTTP server**

[#9](https://github.com/mithunramesh19/blood-multipart/pull/9) → **[#10](https://github.com/mithunramesh19/blood-multipart/pull/10)** → [#11](https://github.com/mithunramesh19/blood-multipart/pull/11) · [Files changed](https://github.com/mithunramesh19/blood-multipart/pull/10/files) · [`PARSER.md`](https://github.com/mithunramesh19/blood-multipart/blob/f01c54cc21b5263d0a63d91036a1e4ab9d581532/PARSER.md)

Give the CLI and persistent worker one reusable Blood parser, paving the way for the Python bridge in [#12](https://github.com/mithunramesh19/blood-multipart/pull/12).

- [ ] **Decision.** Return offsets into caller-owned buffers so consumers can process bytes without copying.
- [ ] **Open question.** How will asynchronous callers prevent a slice from outliving its buffer?
