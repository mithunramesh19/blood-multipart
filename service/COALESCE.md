# Can Gradio group small reads itself?

![Median Gradio request time for identical small input reads](groups.png)

[The previous experiment](README.md) varied the incoming read size.
This time **both paths receive the same 4 KiB reads**. A small
[ASGI wrapper](coalesce.py) groups them before Gradio processes the upload.
Grouping won 70 of 72 pairs, including all 36 Blood pairs.
It helped both parsers far more than switching parsers helped here.

```mermaid
flowchart LR
  A[4 KiB input] --> B[Direct]
  A --> C[Group up to 64 KiB]
  B --> D[Gradio upload]
  C --> D
  D --> E[Check every file after timing]
```

Gradio can schedule file writes on each incoming chunk. Grouping reduces
the number of parser calls and opportunities to schedule writes together.
These timers cannot say which reduction mattered more.

## Reproduce

Use the [dedicated Gradio environment](README.md#show-me), then run

```sh
python -m unittest service.test_coalesce
python -m service.coalesce > /tmp/coalesce.jsonl
python -m service.coalesce_report < /tmp/coalesce.jsonl
```

[144 timed requests](coalesce.jsonl) on shared Linux x86-64 with Gradio
5.49.1, CPython 3.12.14, python-multipart 0.0.37 and Blood 0.0.23. The clock
covers HTTPX dispatch, grouping and copying, parser creation, temporary file
handling and the ASGI response. Prebuilt fixture creation and readback checks
are outside the clock. All 1,632 output files matched in order, name and bytes.
After a warmup the parser order reverses every trial and delivery order
reverses every two trials. Times are medians across 12 trials. Speedup
is the median direct/grouped ratio within pairs.

| Files | Total | Parser | Direct ms | Grouped ms | Speedup | Grouped wins |
|---:|---:|---|---:|---:|---:|---:|
| 1 | 256 KiB | Python | 7.01 | 2.64 | 2.72× | 11/12 |
| 1 | 256 KiB | Blood | 6.69 | 2.59 | 2.63× | 12/12 |
| 1 | 2 MiB | Python | 44.50 | 9.56 | 4.60× | 12/12 |
| 1 | 2 MiB | Blood | 44.59 | 9.09 | 4.87× | 12/12 |
| 32 | 2 MiB | Python | 69.28 | 29.65 | 2.35× | 11/12 |
| 32 | 2 MiB | Blood | 81.55 | 29.18 | 2.59× | 12/12 |

## Limits before deployment

CI checks partial and exact groups, oversized messages and a synthetic ASGI
disconnect that discards pending bytes. Both real Gradio paths return HTTP
413 for a single file one byte above 2 MiB without leaving a file behind.
[Interrupting Gradio itself](DISCONNECT.md) left temporary files on all four
paths. The follow-up tests scoped cleanup.

The wrapper accumulates at most 64 KiB of content before converting it to
bytes. It can hold a pending input message and passes large messages through
unchanged. This is a grouping target, separate from the upload size limit.
There is no flush deadline. A slow sender can delay the first parser callback
or the detection of a size violation. Test paced network uploads, cancellation
and first-part latency before adopting this policy.
