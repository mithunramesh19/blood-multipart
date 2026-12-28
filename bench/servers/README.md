# Two small upload servers, one per parser

This benchmark answers one question: how much work does a server save per
upload if all it does is receive and parse it? It compares **two hand-written
servers**, one in Blood and one in Python with python-multipart. Neither is a
real web server, and nothing here measures FastAPI, where storage and routing
cost far more than parsing. Don't quote these numbers as the speedup an
application would see.

## Results

The gain depends on how many boundaries and headers there are per byte. It is
large for hundreds of tiny files and small for one file.
Speed is Blood divided by Python: median of five rounds, with the lowest and
highest round. Processor time is what the servers use per MiB received.

| Upload | Speed, 1 client | Speed, 4 clients | Python CPU, ms/MiB | Blood CPU, ms/MiB |
|---|---:|---:|---:|---:|
| 1 file of 1 MiB | 1.5x (1.4–1.9) | 1.2x (1.2–1.2) | 0.57 | 0.26 |
| 16 files, 64 KiB each | 1.9x (1.8–2.0) | 1.3x (1.2–1.3) | 0.75 | 0.28 |
| 128 files, 8 KiB each | 3.6x (3.5–3.7) | 2.4x (2.3–2.4) | 1.71 | 0.29 |
| 500 files, 2 KiB each | 7.7x (7.1–8.8) | 5.5x (5.3–5.8) | 4.69 | 0.39 |
| 1,024 files, 1 KiB each | 11.3x (11.0–11.3) | 9.5x (8.7–11.3) | 9.00 | 0.55 |
| 500 files of mixed sizes, 8 MiB in all | 3.2x (3.1–3.4) | 2.4x (2.0–2.5) | 1.22 | 0.36 |
| 1 file of 32 MiB | 1.4x (1.3–1.4) | 1.4x (1.3–1.5) | 0.61 | 0.35 |

The files hold random bytes, the boundary is as long as a browser's, and the
servers read up to 64 KiB at a time. The processor times are from the runs with 4 clients.

- **With 4 clients, the client is often the limit.** Client and servers share the
  same 4 cores. In most rows Blood is close to a server that skips parsing
  altogether, so it can't show more. The processor time doesn't have that ceiling.
- **More clients aren't in the table, because the client becomes the limit.** We
  tried 8 and 16. One file of 1 MiB came out even or slightly slower with Blood
  (0.9x to 1.0x), and the servers that skip parsing were no faster than
  either. 500 files of 2 KiB still gave 4.7x and 3.3x.
- **The data matters.** One file made only of the letter x gives 2.4x with 1 client,
  not 1.5x. python-multipart gets through random bytes faster.
- **Starlette refuses 1,024 files by default.** Its limit is 1,000 files per
  request.
- **Smaller reads favour Blood more.** With reads of up to 4 KiB, one file of 1 MiB
  gives 2.3x with 1 client and 1.7x with 4. That holds for these servers only.
  The Python package behaves the other way: with small reads and one big file it is
  about as fast as python-multipart, or slower.

[All 600 trials](results/2026-12-28.jsonl) come from a shared 4-core Linux x86-64
machine with Python 3.13.18, python-multipart 0.0.37 and Blood 0.0.25.

## Earlier versions of this benchmark

They gave other numbers, and some of them were wrong:

- They reported 1.6x to 1.8x for one file and about 6x for 500 files at 50 clients,
  using only the letter x and trials of about 40 ms.
- With the no-delay setting off, one file and 10 clients, one full run gave
  **0.7x (0.6–2.0)**, so Blood slower, and the next gave 1.9x. On uploads of 8 MiB
  and more, Blood also came out slower, at 0.6x to 0.7x.
- That client sent everything from one thread, and it held back the faster servers.
  On large uploads the servers that skipped parsing were just as slow as Blood,
  while the Python server got more through. We don't know why. It may be
  behind the 0.7x too. Each client now has its own thread.
  With it, turning no-delay off (`--nagle`) no longer changes the result.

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

A full run takes about four minutes. Add `--smoke` for a quick check that
everything works, `--chunk 4096` for smaller reads, or names such as
`one folder` to run only those uploads.

## How it works

- Four long-lived workers per server share one listening socket, bound to
  `127.0.0.1`. Each handles one upload at a time. The servers take turns, and
  the order swaps every round.
- Each trial lasts at least 0.6 seconds. The clients upload again as soon as
  they get an answer.
- Each worker counts the file bytes and requires the closing boundary, and the
  client rejects any other count. The [parity checks](../../parity/README.md)
  compare the actual bytes.
- The two servers also run in a mode that receives the upload and skips
  parsing (`discard`). It shows what the parser can't improve, and where the client
  is the limit.
- `near` is one file that starts a false boundary every 4 KiB.
  `repeats` is one file made only of the letter x.
