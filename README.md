# Blood Multipart

A browser wraps even a single file in a multipart envelope. A receiver must
separate headers and delimiters from the file, including when a network read
cuts a delimiter in half. This experiment ports the streaming callback behavior
of [python-multipart](https://github.com/Kludex/python-multipart) to
[Anomaly Blood](https://github.com/anomalyco/blood).

A server could forward chunks to storage, hash them or reject an incomplete
request without holding an entire file in memory. Python already streams.
The question is how much memory and elapsed time each process needs to
extract exactly the same bytes.

## Run the comparison

```sh
docker build --platform linux/amd64 -t blood-multipart .
docker run --rm --network none blood-multipart
```

The build downloads pinned Blood 0.0.23 and python-multipart 0.0.37 artifacts.
With an inspecting proxy, pass the trusted CA bundle as a BuildKit secret
using `--secret id=ca,src=/etc/ssl/certs/ca-certificates.crt` during the build.
Use a native x86-64 Linux host for measurements. Emulation affects timings.

![Peak memory and throughput by file size](docs/results.svg)

[Recorded run](docs/run.txt) on a shared Linux x86-64 Xeon Platinum 8573C
with CPython 3.13.18. Blood consumed 2,116 KiB peak RSS at both sizes.
Both implementations kept their working sets small as the file grew.
This suggests a lower process baseline for this Blood CLI. It says little
about how many uploads a long-running Python worker can handle concurrently.

Each file repeats a binary block with a near-match for the boundary every
64 KiB. Both commands must reproduce the original SHA-256 before timing.
They then alternate five times reading the same temporary file, with output
discarded. Throughput is payload size divided by median wall time, including
GNU time, process startup and Python imports. Memory is the highest parser
process RSS. The driver, file cache and network are outside those figures.
The [full ranges](docs/run.txt) show why any speed ratio belongs to this run.
A warm HTTP worker, disk writes or a slow network can change the outcome.

See the [Blood API](PARSER.md) and [parity contract](parity/README.md).

## Try a live upload

```sh
docker compose up --build
```

Open [localhost](http://127.0.0.1:3000/). Run the 1 MiB example, then try
64 MiB. Switch between runs in the results menu. Open the verification row
to see the digest and median times. Stop with `docker compose down`.

![Live browser upload and parser comparison](docs/upload.png)

The browser sends one file immediately after selection. Use generated files
for testing. The server stores the request temporarily on disk, checks each
parser's output against the original payload, then replays it three times
per parser. A second upload during measurement receives HTTP 409. The file
limit is 128 MiB. Allow about 256 MiB of temporary disk space. The browser
may also hold the file in memory for hashing.

Upload progress measures the browser sending the multipart request. The bars
measure separate local replays. A slow connection can dominate total latency
even when one parser is much faster. The server is for local experiments only.
