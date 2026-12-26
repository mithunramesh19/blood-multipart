# Multipart callback parity

Use Python 3.11+ in an isolated environment. From the project root, run

```sh
python3 -m pip install -r parity/requirements.txt
python3 -m unittest discover -s parity
python3 parity/check.py --oracle-only
python3 parity/check.py ./blood-multipart
```

The mock tests exercise the comparison code. The oracle-only pass checks whether the
reference agrees with itself across read sizes. Only the last command runs Blood.

The harness sends each raw body to the executable on stdin. Arguments are the
boundary without the protocol's two leading hyphens and the requested read size
(1, 2, 7, 31 or 65536 bytes). A successful parse exits 0 and writes one event per
line. `P` starts a part, `H <key-hex> <value-hex>` reports a header, `D <hex>`
carries body bytes, `E` ends a part and `F` ends the message. Header order,
duplicates and case matter. Consecutive data callbacks can split anywhere.

Malformed messages must exit 1 without emitting `F`. Partial callbacks and error
offsets are outside this comparison. Truncated input is a deliberate policy
difference. Python 0.0.37 can return from `finalize()` without firing `on_end`.
The harness flags those cases and requires Blood to reject them. Applications
should commit output only after successful completion.

These tests target `MultipartParser` callbacks. They compare raw transfer-encoded
bytes and do not exercise form decoding, file spooling or HTTP transport.

## Where the test cases come from

We copied 35 multipart request bodies (the `.http` files) and the Apache 2.0
license from [python-multipart 0.0.37](https://pypi.org/project/python-multipart/0.0.37/#files)
by Andrew Dunham and contributors. The copies in `fixtures/` are unchanged.

The SHA-256 checksum of the source archive is
`fb853e2f2e160cd6139a296c638bb656ab78c5fd37ae07b73e50801b7d936808`.

For 34 of the 35 request bodies, we took the multipart boundary from the first
line of the matching YAML file in python-multipart. The exception is
`single_field_blocks`. The python-multipart test suite skips this case in its
parameterized tests and runs it separately in `test_feed_blocks`, where it
sets the boundary to the literal string `boundary`. We use the same value.

We added 12 test cases. One checks that the parser preserves all 256
possible byte values and sequences that look like multipart delimiters.
Five more cover a truncated closing delimiter, a missing blank line at
the end of the headers, empty input, a line feed without a preceding
carriage return in a header value, and duplicate headers.

The remaining six cases test the parser’s limits. We use header lines of
4,224 and 4,225 bytes and parts with eight and nine headers. We also check
how the parser handles a delimiter followed by 5,000 spaces or by invalid
padding.

![One message read at two sizes](../docs/parity.svg)
