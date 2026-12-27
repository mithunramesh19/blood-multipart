# Local multipart compatibility lab

[Run the integrated Gradio, Kubernetes and AI suite](../pipeline/CLUSTER.md).

![Decision path for a parser replacement](suite.png)

The goal is to decide whether to replace a parser in a particular service.
Start with the actual file sizes, read widths and failure modes of that
service. Hold the consumer fixed and compare Python with the Blood shared
library. Then change one downstream policy and repeat with both parsers.

## Run the local checks

Start in the repository root with the [Blood toolchain](../native/README.md)
and an isolated Python 3.12 environment on Linux x86-64 as a non-root user.

```sh
python -m pip install --require-hashes -r parity/requirements.txt
python -m pip install -r search/requirements.txt -r search/db-requirements.txt
export QA_DIR="$(mktemp -d)"
sh search/squad.sh
bash lab/check.sh local
```

Run `sh native/build.sh` first when running individual checks without the local command.

The service checks install pinned Gradio dependencies in a temporary
environment. The database checks start a temporary PostgreSQL instance
without a TCP listener. The local command needs network access for package
installation. Once built, use `bash lab/check.sh databases` or
`bash lab/check.sh service` for one group. Docker and kind are optional.
The individual guides include full benchmark commands and raw results.

| Experiment | How Blood helps or where the gain comes from |
| --- | --- |
| [Borrowed buffers](../native/BORROW.md) | Blood returns offsets for synchronous consumption. Views reduce Python allocation peaks, with mixed speed results. |
| [Search engines](../search/DATABASES.md) | Blood is outside this comparison. SQLite and PostgreSQL rank identical passages differently. |
| [TCP streams](../native/STREAMS.md) | Blood improved the fast-sink median at the larger socket setting. Slower readers erased the gain. |
| [Compiler](../native/COMPILER.md) | Blood build settings change binary size. Identical hashes expose noise in the speed comparison. |
| [Gradio](../service/README.md) | Blood plugs into the existing handler. Its performance depends on incoming read size. |
| [SQL publication](../search/PUBLISH.md) | The bridge supplies completion events. Database transactions prevent partial reads. Blood lost all four large-body timings. |
| [Read grouping](../service/COALESCE.md) | Both parsers benefited. The larger improvement came from grouping at the application boundary. |
| [Interruptions](../service/DISCONNECT.md) | The Gradio integration must clean up files with either parser. Blood alone cannot do it. |
| [Loopback HTTP](../service/LOOPBACK.md) | Blood sees application reads after Uvicorn decodes HTTP. The 32-file case favored Blood more often than one file. |

These are separate experiments. The Gradio upload handler does not call the
database experiment. The TCP driver does not invoke Gradio. Each clock ends
at the last independently verified result in its own guide.

## Can Blood run in a constrained worker?

![Two independent workers replay the upload and interruption matrix](pods.png)

The same Python process loads [Blood's compiled bridge](../native/README.md)
and python-multipart. Blood returns byte offsets. Both paths hash callback
views synchronously, preserving the digest and publication rules from
[the TCP experiment](../native/STREAMS.md). A successful job establishes
that the native library loads under a non-root UID with a read-only
filesystem and survives CPU and memory limits. Kubernetes adds no parser
speedup by itself.

### Run one worker

Use x86-64 Linux, Docker, CPython 3.12 and the [native build setup](../native/README.md).
The image copies just the pinned pure Python library, bridge and stream
driver. No model, database or cluster credentials enter the build context.

```sh
sh native/build.sh
bash lab/image.sh
docker run --rm --network none --read-only blood-lab:local --smoke > /tmp/docker.jsonl
python -m native.streams --report < /tmp/docker.jsonl
```

The [local Docker replay](docker.jsonl) contains 48 complete and 16 interrupted
requests. The smoke run uses one round per setting.

### Scale to two Kubernetes workers

Install kind 0.27.0 and kubectl 1.32 on a Docker host with cgroup delegation.
Run `bash lab/kind.sh`. It creates a disposable local cluster with a private
kubeconfig, loads the image and checks both pod logs before removing the
cluster. The printed directory preserves the logs. The local development
host lacked rootless systemd delegation, so the [workflow](../.github/workflows/experiments.yml)
runs kind on an Ubuntu runner. Confirm the Kubernetes step there.

Each pod runs 512 uploads over loopback. Check for 384 successes and 128
interruptions per pod. The [Job](job.yaml) allows two pods concurrently and
caps each at one CPU and 128 MiB. Scheduling may serialize them. This checks
replication and resource limits. Cross-pod service routing, persistent
storage and scale-out efficiency require separate measurements.
