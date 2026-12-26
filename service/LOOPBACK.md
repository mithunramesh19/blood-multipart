# What does the Gradio parser actually receive?

![Median end-to-end elapsed time by client send size](loopback.png)

[Swapping the parser in Gradio](README.md) gave HTTPX control over each ASGI
read. Real servers can combine writes or split them. This probe binds Uvicorn
to an ephemeral port on 127.0.0.1, starts its h11 HTTP/1.1 handler and sends
chunked multipart requests over TCP. It records the sizes of nonempty ASGI
body messages after HTTP decoding. These are the inputs visible to Gradio,
not packets or socket read sizes.

Blood handles multipart parsing after HTTP decoding. The [same verification
code](upload.py) requires exactly one selected parser, original filenames,
file order and byte equality. The sum of observed message lengths must match
the complete multipart body. Each request sends 2 MiB of payload.

## Show me

After the [service setup](README.md#show-me), use the dedicated Gradio
interpreter from the repository root.

```sh
python -m service.loopback > /tmp/loopback.jsonl
```

CI runs one pair per cell after warming both implementations. The [saved
run](loopback.jsonl) alternates parser order for twelve pairs per cell.

| Files | Client chunk | ASGI reads per request | Python median | Blood median | Blood wins |
|---|---|---|---|---|---|
| 1 | 4 KiB | 10–127 | 97.66 ms | 97.33 ms | 4/12 |
| 1 | 64 KiB | 9–9 | 62.86 ms | 64.79 ms | 6/12 |
| 32 | 4 KiB | 11–65 | 118.42 ms | 111.55 ms | 10/12 |
| 32 | 64 KiB | 9–9 | 72.43 ms | 69.20 ms | 9/12 |

Blood won 19 of 24 pairs on the 32-file requests and 10 of 24 on single
files. Each median is computed separately, so a lower median need not
imply more paired wins. Both paths reuse a warm HTTP client. The timer
includes the sender, server, parsing, file handling and response, excluding
post-response verification. Client and server share an event loop. Sender
sizes run in fixed order. Shared-host scheduling and HTTP framing affect
the result. No throughput or universal speed guarantee follows.

Before enabling [read grouping](COALESCE.md), observe the server's actual
message sizes under independent clients. Test a flush deadline for slow
senders and preserve [interruption cleanup](DISCONNECT.md).
