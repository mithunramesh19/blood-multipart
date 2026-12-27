# What did the parser save on real read boundaries?

![Median process CPU per upload at a 4 KiB sender width](replay.png)

[The HTTP trial](LOOPBACK.md) changed network scheduling as well as the
parser. Freeze the 96 recorded sequences of nonempty ASGI body lengths.
Regenerate the same request bytes and feed each sequence to **both**
parsers, including traces originally produced on the other path. Repeat
with the client's original writes to isolate the effect of regrouping.

The sink consumes a borrowed view and hashes it synchronously. Each run
checks the ordered payload digest, part lengths and completion. The clock
covers parsing, callbacks and verification. It excludes HTTP, Gradio, file
I/O and preparing the input. Linux getrusage counts user and system CPU in
the process. The [raw data](replay.jsonl) also includes wall time, minor
faults and involuntary context switches. Each row averages five timed
uploads after warmup. Faults and interruptions are totals for those five.

| Files | Client KiB | Schedule | Median writes | Python CPU ms | Blood CPU ms | Blood wins |
|---|---:|---|---:|---:|---:|---:|
| 1 | 4 | Client | 513 | 3.635 | 3.139 | 23/24 |
| 1 | 4 | ASGI | 48.5 | 2.225 | 1.495 | 24/24 |
| 1 | 64 | Client | 33 | 2.551 | 1.600 | 23/24 |
| 1 | 64 | ASGI | 9 | 2.281 | 1.431 | 24/24 |
| 32 | 4 | Client | 513 | 3.702 | 3.011 | 21/24 |
| 32 | 4 | ASGI | 29.5 | 2.557 | 1.626 | 24/24 |
| 32 | 64 | Client | 33 | 2.524 | 1.571 | 24/24 |
| 32 | 64 | ASGI | 9 | 2.466 | 1.528 | 24/24 |

Fewer writes mean fewer Python calls and fewer opportunities to cross the
native bridge. Both paths benefit. Blood used less CPU on all 96 ASGI
replays, yet won only 10 of 24 single-file HTTP pairs. The saving is under
one millisecond in each ASGI median comparison. This test cannot separate
scanning from callback costs. Repeated identical schedules are paired
controls, not 96 independent samples of production traffic.

## Reproduce

Use the [Gradio environment](README.md#show-me) and the release bridge.

```sh
python -m unittest service.test_replay
python -m service.replay > /tmp/replay.jsonl
```
