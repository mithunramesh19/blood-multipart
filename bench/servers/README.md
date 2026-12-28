# Two small upload servers, one per parser

This benchmark answers one question: how much work does a server save per
upload if it only parses it? It compares **two hand-written servers**, one in
Blood and one in Python with python-multipart. Neither is a real web server,
and nothing here measures FastAPI, where storage and routing cost far more than
parsing. Don't quote these numbers as the speedup an application would see.

## Results

Every upload carries the same 1 MiB of text. Only the number of files it is cut
into changes. From 1 file to 1,024, Python loses 87% of its speed and Blood 27%,
because python-multipart handles every header and boundary in Python code.

50 clients, reads of up to 64 KiB, median of five rounds:

| Files in one upload | Python MiB/s | Blood MiB/s | Blood / Python (range) |
|---:|---:|---:|---:|
| 1 | 3,340 | 5,474 | 1.6x (0.9–1.7) |
| 16 | 2,788 | 5,184 | 1.9x (1.7–1.9) |
| 128 | 1,613 | 4,783 | 3.0x (2.7–4.0) |
| 500 | 745 | 4,623 | 6.3x (5.5–6.3) |
| 1,024 | 433 | 4,020 | 9.4x (8.9–10.2) |

- **Starlette refuses the last row by default.** It allows 1,000 files per
  request, so 500 files is the largest case here that a default FastAPI app accepts.
- **One file can go either way.** In one of the five rounds Blood was slower.
- **The network setting matters.** Without the client's no-delay setting, Blood
  was slower with one file and 10 clients: 0.7x (0.6–2.0), against 1.7x with it
  on. The sender then waits for the receiver before sending its last small
  piece. All rows above have the setting on. `--nagle` turns it off.

[All 560 trials](results/2026-12-28.jsonl), with memory, processor time and
latency, come from a shared 4-core Linux x86-64 machine with Python 3.13.18,
python-multipart 0.0.37 and Blood 0.0.25. The client runs on the same
4 cores as the servers, which limits the fastest rows.

## Run it

You need Linux x86-64, Blood, Clang with LLD, and Python 3.11 or newer. From the
repository root:

```sh
python -m pip install -r parity/requirements.txt
blood build servers.main --release -o bench/servers/worker
cd bench/servers
python -m unittest
python loadtest.py > trials.jsonl
python loadtest.py --report < trials.jsonl
```

A full run at one read size takes under a minute. Add `--smoke` for a quick check that
everything works, `--chunk 4096` for smaller reads, or profile names such as
`one folder` to run only those.

## How it works

- Four long-lived workers per parser share one listening socket, bound to
  `127.0.0.1`. Each handles one upload at a time. The two parsers take turns,
  and the order swaps every round.
- Each worker counts the file bytes and requires the closing boundary.
  The client rejects any answer other than exactly 1,048,576 bytes.
  The [parity checks](../../parity/README.md) compare the actual bytes.
- `near` is one file that starts a false boundary every 4 KiB. It checks that
  lookalikes don't slow either parser down.
- Throughput is 1 MiB times the number of uploads, divided by the time they
  took. The ratio compares the two parsers within each round.
