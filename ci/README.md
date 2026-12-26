# Walk through the experiments
See the [illustrated decision guide](../docs/SHOW.md) for the measured tradeoffs.


From the repository root, use `python ci/replay.py --read 11 14 15` for
a short reading session. Drop `--read` to run a focused check against each
decision's original code. Omit the numbers for the complete sequence.
Every section links to its PR and records the next question worth testing.

| Question | Read | What changed the next experiment |
| --- | --- | --- |
| Can Blood preserve the bytes? | [#1–4](../docs/UPLOADS.md#preserve-the-original-bytes) | Independent parsing and hash checks made the speed comparison meaningful. |
| What happens when uploads overlap? | [#5–9](../docs/UPLOADS.md#find-the-cost-of-concurrency) | Warm workers, framing and TCP settings changed which costs were visible. |
| Can a FastAPI user benefit? | [#10–15](../docs/UPLOADS.md#follow-an-upload-through-the-framework) | The larger file also rolled to temporary storage. Hold bytes fixed to isolate the policy. |
| Can a consumer start early? | [#16–23](../docs/SEARCH.md) | Early search is provisional. With concurrency, measure queue delay through validation. |
| Can the reader cite an answer? | [#24–32](../docs/SEARCH.md#24-match-a-full-passage-at-once) | The Blood scanner helped with either parser. More passages helped some questions and hurt others. |

**Read the branches as a graph.** #1 and #2 both started on main.
The base of #3, `integration/verified`, combined earlier snapshots of the
harness and reader. #21 and #22 both started from #20. #23 continued
from #21. #22's multi-file FastAPI checks live on its own branch.
[#27](https://github.com/mithunramesh19/blood-multipart/issues/27) is a
boundary-matching issue. The chain from #26 continues at #28.

## Reproduce the checks

The guide alone requires only Python. For tests, use a full fetch of the
repository including the unmerged branches, Linux x86-64, CPython 3.12,
Blood 0.0.23, Clang and LLD 19, GNU time and curl on PATH. The
[runner setup](setup.sh) pins the compiler download and checksum.
Use a clean virtual environment and dedicated directories for model files.

```sh
git fetch origin
python -m pip install --require-hashes -r parity/requirements.txt
python -m pip install -r ci/requirements.txt
export QA_DIR="$(mktemp -d)" POTION_DIR="$(mktemp -d)"
export OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
sh search/model.sh
sh search/squad.sh
sh search/reader.sh
python ci/replay.py 1 2 22
python ci/replay.py
bash ci/check.sh
```

[GitHub Actions](../.github/workflows/experiments.yml) reports current
and historical checks independently on PRs containing this workflow,
on pushes to main and on manual runs. The history summary lists one
outcome per revision. [Pinned heads](heads.tsv) capture the 31 original PRs plus #33 and #34.
Their branches and past checks remain unchanged.
The [replay](replay.py) uses git archive in temporary directories. A
missing commit fails explicitly. Fetch a missing PR with, for example,
`git fetch origin refs/pull/22/head` and confirm the pinned commit exists.
Run only on trusted snapshots.

The [historical checks](snapshot.sh) exercise the change introduced by each
PR. #2 borrows #1's independent reference harness. #9 shortens the loopback
TCP trial to two requests per visit. #15 drives the real ASGI probe in
isolated processes and validates both saved traces. Docker networking,
browser rendering and high-load timing remain separate experiments.
The [current checks](check.sh) rebuild all three native artifacts and
run the integration, retrieval and citation tests against both parsers.
Throughput on a shared runner is diagnostic. CI gates correctness.

## Add an experiment

1. Record the decision, cost, reference implementation and observation
   that would reverse it. Identify the clock boundaries and choose a
   failure case before collecting results.
2. Add a small deterministic test to the current suite. Include original
   and candidate paths. Check the bytes, offsets or citation before
   accepting timing data. See the [review checklist](../search/REVIEW.md).
3. When preserving another historical checkpoint, append the immutable
   SHA and PR number to the manifest, a matching guide entry and a case
   in the replay script. Update the expected list in the manifest test.
   Run the new number alone and review both CI jobs.
