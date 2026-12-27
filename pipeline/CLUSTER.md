# From a Gradio upload to a cited answer across pods

![A Gradio Job sends decoded uploads to an HTTP reader Deployment through a ClusterIP Service](cluster.png)

[The four-way experiment](GATEWAY.md) now runs in a disposable kind cluster.
A Job drives an in-process Gradio ASGI application. It reads the temporary
files back, checks their bytes and sends their text and the question to
`http://reader:8080/answer`. The two processes share no upload volume.
The reader verifies each ONNX citation against its retrieved passages.
Only the driver uses the question set to score the predictions.

## Reproduce

Start at the repository root on Linux x86-64 with Docker, Python 3.12,
the [Blood toolchain](../native/README.md) and a virtual environment.

```sh
python -m pip install --require-hashes -r parity/requirements.txt
export QA_DIR="$(mktemp -d)"
sh search/squad.sh
sh search/reader.sh
sh native/build.sh
sh search/build_split.sh
bash pipeline/image.sh
bash pipeline/docker.sh > /tmp/answers-smoke.jsonl
python -m pipeline.gateway --smoke --report < /tmp/answers-smoke.jsonl
```

The [Docker smoke run](docker.jsonl) checks a known exact answer four
times on a private network. The image stages the pinned Gradio and reader
requirements on the host, then copies them and the verified model into a
non-root Python 3.12 container. Build for the same Linux architecture and
Python version as the runtime. The image includes the evaluation corpus.
The benchmark is unsuitable for private data or public ingress.

For the full run install kind 0.27.0 and kubectl 1.32.2 on a host with
cgroup delegation and run `bash lab/check.sh answers`. This also runs
[the stream checks](../lab/README.md) in the same disposable cluster.
The workstation supports Docker but lacks rootless delegation for kind.
The Actions runner performs the actual Kubernetes deployment.

## Acceptance checks

The [manifest](cluster.yaml) gives each pod one CPU and 768 MiB, a
read-only root and writable temporary storage. A readiness check waits for
the resident model. Each of 24 questions crosses both parsers and both
splitters after warm-up. Expect 96 rows and the same 15 exact citations
per arm as the saved local run. [The parity check](parity.py) rejects drift
in the question, arm, answer, document, offset, label or passage count.
Timings may differ. Actions uploads the rows in the **answers** artifact.
Use `python -m pipeline.gateway --report < answers.jsonl` to inspect them.

Blood handles multipart events in the Job and passage offsets in the
worker. SQLite handles ranking and ONNX handles inference. The unranked
[posting kernel](../postings/README.md) remains experimental. Each request
builds a private index. The sequential driver measures a service hop,
without concurrent tenants, durable storage or a scale-out claim.
