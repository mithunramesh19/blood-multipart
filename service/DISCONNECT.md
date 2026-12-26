# Who removes a partially written Gradio upload?

![Eight interrupted requests left twelve files before cleanup and zero with it](cleanup.png)

The [grouping wrapper](COALESCE.md) discarded pending bytes on ASGI
disconnect. Gradio 5.49.1 had already written earlier bytes to temporary
files. **All eight interrupted controls left files behind.** Both Python
and Blood showed the same behavior with direct and grouped delivery.

The [local experiment](disconnect.py) wraps Gradio's multipart handler
only in the dedicated test process. Its existing error path closes and
unlinks files on a Gradio size violation. A disconnect or cancellation
takes a different path. The subclass also catches those two exceptions,
closes and unlinks only files in that request's private staging list,
then re-raises the interruption. No directory sweep is needed.

```mermaid
flowchart LR
  A[Stage files] --> B{Final ASGI read}
  B -->|Last five bytes| C[Gradio returns verified files]
  B -->|Disconnect or cancel| D{Cleanup enabled?}
  D -->|No| E[Staged files remain]
  D -->|Yes| F[Close and unlink request files]
  F --> G[Propagate interruption]
```

## Reproduce

Use the [isolated Gradio setup](README.md#show-me) and rebuilt native
bridge. Run the following from the repository root.

```sh
python -m unittest service.test_disconnect
python -m service.disconnect > /tmp/disconnect.jsonl
```

[24 observations](disconnect.jsonl) cross both parsers with direct 4 KiB
delivery and grouping to 64 KiB. Every request gets a private test folder
with an unrelated file. The harness records new files **before** disposing
of that folder. All 24 unrelated files survived unchanged.

| Final ASGI input | Cases per policy | Original files left | Scoped cleanup files left |
|---|---:|---:|---:|
| Disconnect during one file | 4 | 4 | 0 |
| Inject CancelledError during the second file | 4 | 8 | 0 |
| Deliver last five bytes for two files | 4 | 8 valid outputs | 8 valid outputs |

Each request carries 131,329 payload bytes. A disconnect replaces the final
five wire bytes with an ASGI disconnect event. The original route left
131,329 bytes on disk with direct delivery and 130,991 with grouping.
Cancellation also tests the first, already completed part. Every
interruption propagated. Every successful response returned HTTP 200
with exact ordered names and bytes.

This probes interruptions while Gradio awaits the next input. It does
not cover concurrent writes, filesystem errors, process termination or
disconnects after parsing. The cleanup depends on a private Gradio list.
Keep it in the test process until those cases and version changes are
covered. The installed package and the underlying parsers are unchanged.

A second test runs two Gradio handlers concurrently in one temporary
directory with two files each. Both pause awaiting input. Cancelling each
task in turn leaves four, then two, then zero files and closes every owned
handle. This check targets the handlers directly, outside the HTTP route.
