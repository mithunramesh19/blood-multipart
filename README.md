# Blood Multipart

[Use the Python SDK](sdk/PACKAGE.md) · [Build from source](sdk/README.md) · [Try the demo](sdk/demo.py)

[Walk through the PR decisions and run their checks](ci/README.md).

The [Blood library](pkg/multipart/) parses streaming multipart requests.
[Use the API](PARSER.md) or [review the product scope](PRODUCT.md).
The CLI, HTTP workers and dashboards demonstrate and test the library.
They are separate from its dependencies.

To compare the same FastAPI endpoint with both parsers in Docker, see the
[FastAPI experiment](framework/README.md). The browser demo below measures
standalone parsers and has a different timing boundary.

[Compare eight file formats](formats/README.md) under the same FastAPI upload path.

For the controlled 500-file comparison, open
[the folder experiment](http://127.0.0.1:3000/load#folder) after starting Docker.
The 1,024-file case exceeds Starlette’s default file limit.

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

## Concurrent HTTP uploads

Run `docker compose up --build` and open [the concurrency lab](http://127.0.0.1:3000/load#batch).
Choose a workload and press **Run test**. The plots update after each timed
round. Select a point or a client count to inspect all three metrics. The
heatmap opens recorded workloads and remains fixed during a live test.

![Throughput, latency and worker memory](docs/concurrency.png)

**The 10× case is a batch of small files.** At 100 concurrent clients,
1,024 file parts per request and a 4 KiB read limit, Blood delivered 1,801
MiB/s against Python's 174 MiB/s. A fresh run reached 1,775 and 162 MiB/s
respectively. A single file at the same read limit reached 2,434 and
1,017 MiB/s. More headers mean more parsing per payload byte. In the
single-file case both workers spend more of the test moving data.

The [method and raw samples](results/README.md) show every latency observation.
This shared-host experiment measures local HTTP ingestion. A remote client,
TLS, persistence, many more workers or a different request mix could change
the ranking. For bulk uploads, profile client CPU and network bandwidth on
independent hosts before investing in parser changes.

[Compare three boundary scanners at every split](native/boundary/README.md).

[Follow up with early mismatches and adapter copies](native/boundary/PREFIX.md).
