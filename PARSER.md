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

1. Call `Parser.new(boundary)`. It returns `.None` for an empty boundary, one over
   256 bytes or one containing CR or LF. Keep one parser per request.
2. Call `step` on the unread slice. On `More`, retain the slice and append more bytes.
   On `Invalid`, discard the request. Otherwise consume `used` bytes **after** handling the event.
3. For `Header`, read the name before `colon` and the value from `value_start` to
   `used - 2` exclusive. For `Data`, stream the first `used` bytes to your sink.
   `Next` ends one part and opens the next. `Close` and `Empty` complete the message.
4. Require `finished()` at EOF. A provisional write should become visible only after success.

Only a possible delimiter suffix or an unfinished header needs to survive a
read. Each part allows eight header lines of at most 4,224 bytes each.
The parser skips epilogues and preambles, except that a body whose first byte
after any leading line breaks is `-` must open with the delimiter. Anything else
starting with `-` is rejected, as in python-multipart.

Header values are raw bytes. Only leading spaces are removed, so a value can hold
leading tabs, trailing whitespace or control bytes such as NUL. Validate values
before using them in paths, logs or other headers.

The parser leaves transfer decoding, filenames, request quotas, storage and HTTP
handling to the caller. This is an experimental subset of the low-level parser.
It has no production safety guarantee.
