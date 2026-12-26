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

## Fixture provenance

The 35 unmodified `.http` bodies and Apache 2.0 license in `fixtures/` come from
[python-multipart 0.0.37](https://pypi.org/project/python-multipart/0.0.37/#files)
by Andrew Dunham and contributors. The source archive SHA-256 is
`fb853e2f2e160cd6139a296c638bb656ab78c5fd37ae07b73e50801b7d936808`.
The boundary map uses the first line of each corresponding upstream YAML file
except `single_field_blocks`. Upstream excludes that file from parametrized tests
and passes `boundary` explicitly in `test_feed_blocks`. We follow that test.

Six additional cases cover every byte value with false delimiters, a truncated
closing delimiter, missing header terminator, empty input, bare LF and duplicate
headers.

Six limit checks cover headers of 4,224 and 4,225 bytes, eight and nine
headers, 5,000 spaces of delimiter padding and invalid padding.

![One message read at two sizes](../docs/parity.svg)
