# Can Blood run in a constrained worker?

![Two independent workers replay the upload and interruption matrix](pods.png)

The same Python process loads [Blood's compiled bridge](../native/README.md)
and python-multipart. Blood returns byte offsets. Both paths hash callback
views synchronously, preserving the digest and publication rules from
[the TCP experiment](../native/STREAMS.md). A successful job establishes
that the native library loads under a non-root UID with a read-only
filesystem and survives CPU and memory limits. Kubernetes adds no parser
speedup by itself.

## Run one worker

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

## Scale to two Kubernetes workers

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
