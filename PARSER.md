# Streaming API

![Multipart wire format and events](docs/parser.svg)

The [multipart library](pkg/multipart/parser.blood) takes byte slices and emits
events. Its [manifest](pkg/multipart/package.blood) grants no host capabilities.
The [CLI](app/main.blood) and [benchmark worker](app/worker.blood) supply the
input and decide what to do with the bytes.

## Run the example

With Blood 0.0.23 and Clang 19 on Linux x86-64, run these commands from the
workspace root.

```sh
blood check
blood test
blood build app.main --release -o blood-multipart
printf '%b' '--edge\r\n\r\nabc\r\n--edge--' | ./blood-multipart edge 11
```

Expect a part start, hex chunks forming `616263`, part end and completion.
Add `raw` after the read size to emit just `abc`. Raw mode concatenates
parts, so use events when the distinction matters.

The CLI accepts a read size from 1 byte through 1 MiB. It exits 0 on
completion, 1 for malformed or truncated input, 2 for bad arguments and 3 for
an I/O failure. Discard partial output on any failure.

## Use the library

Include `pkg/multipart` among your workspace members and add
`Dep { name: "multipart", caps: [] }` to the consuming package's `deps`.
See the [app manifest](app/package.blood) and [consumer tests](app/parser_tests.blood).

1. Give `multipart.Parser.new(boundary)` the boundary parameter without the
   delimiter's two leading hyphens. It returns `.None` for an empty value,
   more than 256 bytes, or any CR or LF. Keep the parser from `.Some(p)` for
   one request. Construction copies the boundary.
2. Call `p.step(unread)` on the unread slice. On `.More`, retain the entire
   slice and append more bytes. On `.Invalid`, discard the request. Otherwise
   handle the event before consuming `p.used` bytes.
3. For `.Header`, the name is `unread[..p.colon]` and the value is
   `unread[p.value_start..p.used - 2]`. For `.Data`, stream `unread[..p.used]`
   to your sink. These offsets apply only to the current event.
4. `.Begin` opens the first part. `.HeadersDone` starts its payload. `.Next`
   ends one part and opens the next. `.Close` and `.Empty` complete the
   message. Ignore bytes consumed by `.Skip`.
5. Require `p.finished()` at EOF. Publish provisional writes only after success.

Each part allows eight header lines of at most 4,224 bytes each, excluding
CRLF. The parser skips preambles and epilogues. The caller handles transfer
decoding, filenames, request quotas, storage and HTTP. This experimental
subset of the low-level parser has no production safety guarantee.
