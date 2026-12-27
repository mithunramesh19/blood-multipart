# From multipart uploads to cited answers

The clearest end-to-end gain came from splitting passages in Blood (#31).
Parser batching helped most with many small parts (#30). All four combinations returned the same
citations. For accuracy, compare the evidence available
to the reader with the answer it actually chose (#32).

Use the linked revision for each check. For example, run
`git worktree add --detach ../check-16 0c8db93` and work from that checkout's
root. Use CPython 3.12 on Linux x86-64. Install `framework/requirements.txt`
and, where present, `search/requirements.txt` with `python -m pip install -r`.
Use the [model setup](../search/README.md#local-embeddings) for #19 and #25
(`POTION_DIR`), the [corpus setup](../search/HELDOUT.md) from #28 (`QA_DIR`)
and the [reader setup](../search/ANSWERS.md) for #32. Rebuild native libraries in their own checkout with
Blood 0.0.23 and Clang/LLD 19. Report commands replay saved measurements.

### [#16](https://github.com/mithunramesh19/blood-multipart/pull/16) Keep the default spool limit

Eight simultaneous 2 MiB files finished sooner in memory but added about
9–12 MiB of peak process RSS including the client. Next, hold bytes fixed
and test Blood with several files in one request under a memory cap.

[0c8db93](https://github.com/mithunramesh19/blood-multipart/blob/0c8db93/formats/STAGES.md) · `sh native/build.sh && PARSER=blood python -m unittest formats.test_burst`

### [#17](https://github.com/mithunramesh19/blood-multipart/pull/17) Start extraction at a completed part

Both parsers delivered Markdown after 327,680 of 2,359,463 wire bytes.
The offline consumer trusts part order and must discard work on failure.
Next, cancel a Blood upload while a downstream index write is pending.

[77204f0](https://github.com/mithunramesh19/blood-multipart/blob/77204f0/formats/STAGES.md) · `sh native/build.sh && PARSER=blood python -m unittest formats.test_ingest`

### [#18](https://github.com/mithunramesh19/blood-multipart/pull/18) Preserve passage coordinates

Groups of 128 words kept Unicode character offsets independent of reads.
A boundary can separate related words. Next, compare Blood spans against
Python on mixed scripts, repeated text and partial final groups.

[560acc2](https://github.com/mithunramesh19/blood-multipart/blob/560acc2/search/README.md) · `python -m unittest search.test_chunks`

### [#19](https://github.com/mithunramesh19/blood-multipart/pull/19) Share one offline encoder

Potion produced normalized 256-dimensional vectors and ranked a related
passage above a distractor. This small check leaves contextual relevance
open. Next, verify identical rankings on text from both multipart parsers.

[48293db](https://github.com/mithunramesh19/blood-multipart/blob/48293db/search/README.md) · `python -m unittest search.test_embeddings`

### [#20](https://github.com/mithunramesh19/blood-multipart/pull/20) Separate previews from validated hits

The private index found the first passage after 320 KiB. Blood finished
the first part earlier, yet Python had lower median validated latency in
both passes. Visits overlapped. Next, time downstream work for each parser.

[7ad7942](https://github.com/mithunramesh19/blood-multipart/blob/7ad7942/search/README.md) · `python -m search.report < search/forward.jsonl`

### [#21](https://github.com/mithunramesh19/blood-multipart/pull/21) Profile the passage scanner first

Chunking and slicing took 48–55 ms by median versus 17–18 ms for embedding.
Insertion only appended an in-memory tuple. Next, compare Blood and Python
scanners with matching offsets and a real index build.

[aa49219](https://github.com/mithunramesh19/blood-multipart/blob/aa49219/search/README.md) · `python -m search.report < search/stages.jsonl`

### [#22](https://github.com/mithunramesh19/blood-multipart/pull/22) Test several files in one request

This side branch starts at #20. Only the single-file 2 MiB request rolled
at the default limit. Raising it cut p95 but increased worker memory at
100 clients. Next, run Blood under sustained mixed loads with a hard cap.

[4d6432c](https://github.com/mithunramesh19/blood-multipart/blob/4d6432c/batches/README.md) · `python -m unittest batches.test_report`

### [#23](https://github.com/mithunramesh19/blood-multipart/pull/23) Limit concurrent ingestion

On the #21 line, four slots sped up median previews but increased validated
p95 from about 0.86 s to 1.33–1.41 s for eight arrivals. Keep one slot as
a control. Next, repeat with a faster Blood scanner and include queue time.

[7a78808](https://github.com/mithunramesh19/blood-multipart/blob/7a78808/search/BURSTS.md) · `python -m search.burst_report < search/bursts.jsonl`

### [#24](https://github.com/mithunramesh19/blood-multipart/pull/24) Match a full passage at once

The 128-word regex won all 36 paired bursts with identical spans. Other
widths retain the word scanner. Shared process peaks cannot isolate memory.
Next, compare Blood against this faster baseline in separate workers.

[6f57a17](https://github.com/mithunramesh19/blood-multipart/blob/6f57a17/search/SCANNERS.md) · `python -m search.paired_report < search/scanners.jsonl`

### [#25](https://github.com/mithunramesh19/blood-multipart/pull/25) Look for supporting text

At 128 words, two of six first results identified the right file and only
one contained the expected snippet. Exact labels can miss equivalent
answers. Next, require Blood splitting to preserve the cited text and offset.

[031703a](https://github.com/mithunramesh19/blood-multipart/blob/031703a/search/QUALITY.md) · `python -m unittest search.test_quality`

### [#26](https://github.com/mithunramesh19/blood-multipart/pull/26) Retain a keyword baseline

Correcting file bytes to wire bytes changed #25's first-result score to
2/6. At 128 words BM25 found evidence in three results for 4/6 questions
versus 2/6 for vectors or fusion. Next, test Blood-generated passages on
unseen questions with a fixed token budget.

[e862c43](https://github.com/mithunramesh19/blood-multipart/blob/e862c43/search/QUALITY.md) · `python -m unittest search.test_lexical`

**Open issue [#27](https://github.com/mithunramesh19/blood-multipart/issues/27)**
tracks boundary matching. Keep Blood's existing parser as the control.
For boundary `ABC`, check that `DATA\r\n--A\r\n--ABC\r\n` preserves
`DATA\r\n--A` at every read split before comparing alternative matchers.

### [#28](https://github.com/mithunramesh19/blood-multipart/pull/28) Freeze retrieval before testing

BM25 with heading resets and 32-word overlap put evidence in three results
for 84/96 held-out questions versus 79/96 with fixed windows. The index grew
by 666 passages. Next, check exact cited answers after Blood ingestion.

[5772045](https://github.com/mithunramesh19/blood-multipart/blob/5772045/search/HELDOUT.md) · `python -m search.rank_report search/dev.jsonl search/test.jsonl`

### [#29](https://github.com/mithunramesh19/blood-multipart/pull/29) Time one source-checked answer

Both parsers produced identical citations and 15/24 exact answers. Blood
won 15/30 matched successes over two passes. The nine misses per pass have
no successful latency. Next, isolate Blood parsing and splitting separately.

[820894f](https://github.com/mithunramesh19/blood-multipart/blob/820894f/search/ANSWERS.md) · `python -m search.answer_report < search/answers.jsonl`

### [#30](https://github.com/mithunramesh19/blood-multipart/pull/30) Batch native events

At 256 parts and 64 KiB reads, batching reduced Blood parsing and payload
assembly from 4.83 to 1.57 ms. Two parts gained little. The new ABI requires
a rebuild. Next, include Starlette header callbacks and storage costs.

[65624a3](https://github.com/mithunramesh19/blood-multipart/blob/65624a3/native/README.md) · `sh native/build.sh && python -m unittest native.test_native`

### [#31](https://github.com/mithunramesh19/blood-multipart/pull/31) Separate splitter gains from parser gains

Switching only the splitter to Blood won 30/30 paired successes with either
parser. All four combinations got 15/24 correct. The UTF-32 copy costs
memory. Next, compare concurrent RSS against a streaming Python scanner.

[3fb3739](https://github.com/mithunramesh19/blood-multipart/blob/3fb3739/search/SPLITTER.md) · `python -m search.cross_report < search/crossed.jsonl`

### [#32](https://github.com/mithunramesh19/blood-multipart/pull/32) Choose how much evidence to read

On 72 additional questions, three passages gained seven answers and lost
two versus one passage. Median inference plus citation checks rose from
85.5 to 254.7 ms. Next, include Blood upload and indexing when comparing
a fast preview with a three-passage answer.

[18dc828](https://github.com/mithunramesh19/blood-multipart/blob/18dc828/search/ANSWERS.md) · `sh native/build.sh && python -m search.cutoff --report < search/cutoff.jsonl`

### [#33](https://github.com/mithunramesh19/blood-multipart/pull/33) Replay each decision at its own revision

[ffbd9ea](https://github.com/mithunramesh19/blood-multipart/tree/ffbd9ea/ci)
tests 31 frozen PR snapshots and the current checkout independently. This
preserves the multi-file branch and old parser ABI, at the cost of a full
fetch. Run `python -m unittest ci.test_replay` to check the guide and
manifest. Next, [challenge the delimiter scanner](../native/boundary/README.md)
with mismatches that start a new delimiter. Keep earlier byte checks intact.

### [#34](https://github.com/mithunramesh19/blood-multipart/pull/34) Test a mismatch that begins a new delimiter

[d0fd47c](https://github.com/mithunramesh19/blood-multipart/tree/d0fd47c/native/boundary)
ran 3,336 split schedules and 512 timed uploads. Storing match progress
in a distinct state or in Body did not reduce the bytes held for genuinely
ambiguous prefixes. The fastest implementation depended on read size and
boundary length. Run `sh native/build.sh && python -m unittest native.test_boundaries`.
Next, [put the mismatch near the start](../native/boundary/PREFIX.md) to
see how much input Blood retains after ambiguity has ended.

### [#35](https://github.com/mithunramesh19/blood-multipart/pull/35) Release a rejected prefix earlier

[ba07a81](../native/boundary/PREFIX.md) measured 576 uploads. With one-byte
reads and a 64-byte boundary, checking an early mismatch reduced peak
pending bytes from 67 to one. A late mismatch removed the advantage.
Run `sh native/build.sh && python -m unittest native.test_prefix`.
Keep the current scanner until a cheaper check wins on realistic read sizes.
