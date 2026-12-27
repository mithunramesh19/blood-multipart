# Two producers, two readers and one persistent volume

![Local burst control with and without a retry](stress.png)

[The previous cluster](CLUSTER.md) sent one request at a time. The new
[manifest](stress.yaml) adds an Indexed Job and a two-replica StatefulSet
in the same disposable kind cluster. Each producer uses one stable DNS
name. We verified [kind](https://github.com/kubernetes-sigs/kind) and
[Kubernetes indexed jobs](https://kubernetes.io/docs/tasks/job/indexed-parallel-processing-static/)
as starting points. Direct routing lets us prove each replica handled work.

```mermaid
flowchart LR
  A[Producer 0 · Gradio] -->|pairs| C[Reader 0 · SDK]
  B[Producer 1 · Gradio] -->|pairs| D[Reader 1 · SDK]
  C <--> E[(One node · RWO volume)]
  D <--> E
  C --> F[SQLite top three + ONNX]
  D --> F
```

The [driver](stress.py) uploads two Markdown volumes per question through
Gradio with the installed SDK parser. It verifies the file bytes, then
sends two concurrent HTTP requests to its reader. Local uploads are serial
inside each producer because the parser patch affects that interpreter.
We alternate Python and Blood pairs, reversing the initial order after
restart. The [reader](shelf.py) admits one body before parsing and drains
other valid bodies in 64 KiB pieces. Busy clients wait one second per
HTTP 429, with at most four retries. Clocks include upload, waiting for
the pair, retries, retrieving three passages and checking the citation.

## Local control

[192 attempts](local_stress.jsonl) on shared Linux with two producers and
two separate reader processes, without Kubernetes limits. For each phase
and engine 31 of 48 citations were exact. The [report](stress_report.py)
compares every prediction with the [frozen four-arm run](UNSEEN.md).
No document, character offset or answer changed.

| Engine | Initial p95 ms | Restart p95 ms | No retry median ms | One retry median ms |
|---|---:|---:|---:|---:|
| Python | 1,500 | 1,497 | 337 | 1,330 |
| Blood | 1,414 | 1,525 | 288 | 1,332 |

Each cell had 24 retries in 48 attempts. The overall median falls between
two groups and hides the one-second wait. Paired success speedups were
1.019× before restart and 1.007× after. Neither establishes a repeatable
end-to-end advantage. Blood reduced the single observed cold snapshot
from 113 to 56 ms. There were 190 hits and no rebuild after restart.
Reuse bypasses the splitter and limits how much it can help.

## Run and challenge it

Use the [cluster prerequisites](CLUSTER.md) and run the following at the
repository root. The local control needs service and reader requirements
installed together with the SDK in a separate environment.

```sh
bash pipeline/unseen.sh
python -m pipeline.stress --report < pipeline/local_stress.jsonl
bash pipeline/local_stress.sh
# On a Docker host with kind and kubectl
bash lab/check.sh answers
```

[The harness](stress.sh) confirms both pod UIDs change before reissuing
the Job. The report requires overlapping producer windows, four distinct
reader processes, two snapshot keys, exactly one build per engine and
the complete question matrix. CI uploads stress.jsonl as the stress
artifact. It fails on changed evidence, missing work or a second build.

The initial experiment capped each container at one CPU and 768 MiB.
[The next experiment](QUEUE.md) halves the reader limit and compares two schedules. Process peak RSS
excludes other pods and kernel memory. This test bounds active inference,
leaving TCP handler threads and total disk consumption unbounded. No claim
of safe internet exposure, cross-node failover or memory saturation.
Compare a producer that waits for a known free slot before retransmitting
a document. Preserve the same questions, concurrency and citation checks.

## When two cited answers differ

![Separate the original passage from the expected answer](drift.png)

A prediction passes the citation check if it points to the original
text. The accuracy check compares the document, offset and answer with
the annotated references. The replay also compares against the frozen
Python prediction in [unseen.jsonl](unseen.jsonl), including its mistakes.

If that final comparison fails, retain the question ID, phase, engine,
mode, producer and both spans. A span lists the zero-based document
number, starting character and character count. Use the ID to locate
the reference in the pinned corpus. Compare the same input, model,
tokenizer, runtime and CPU before attributing a change to the parser.
The diagnostic omits answer text. A changed prediction still fails the run.
