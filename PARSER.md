# Streaming API

![Multipart wire format and events](docs/parser.svg)

With Blood 0.0.23 on Linux x86-64 and clang available, run

```sh
blood test
blood build --release -o blood-multipart
printf '%b' '--edge\r\n\r\nabc\r\n--edge--' | ./blood-multipart edge 11
```

Expect a part start, hex chunks forming `616263`, part end and completion.
Add `raw` after the read size to emit just `abc`. Raw mode concatenates
parts, so use events when the distinction matters.

Pass the boundary without the two leading hyphens. The CLI accepts 1–256 bytes
without CR or LF and a read size from 1 byte through 1 MiB. It exits 0 on
completion, 1 for malformed or truncated input, 2 for bad arguments and 3 for
an I/O failure. Discard partial output on any failure.

## Integrating the state machine

1. Construct `Parser.new(boundary)` with a validated boundary. Keep one parser per request.
2. Call `step` on the unread slice. On `More`, retain the slice and append more bytes.
   On `Invalid`, discard the request. Otherwise consume `used` bytes **after** handling the event.
3. For `Header`, read the name before `colon` and the value from `value_start` to
   `used - 2` exclusive. For `Data`, stream the first `used` bytes to your sink.
   `Next` ends one part and opens the next. `Close` and `Empty` complete the message.
4. Require `finished()` at EOF. A provisional write should become visible only after success.

Only a possible delimiter suffix or an unfinished header needs to survive a
read. Each part allows eight header lines of at most 4,224 bytes each.
The parser skips preambles and epilogues. It leaves transfer decoding, filenames,
request quotas, storage and HTTP handling to the caller. This is an experimental
subset of the low-level parser. It has no production safety guarantee.
