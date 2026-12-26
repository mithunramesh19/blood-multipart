# How long does Blood keep a rejected prefix?

[The previous trial](README.md) ended a read with bytes that could still
form a delimiter. For a 64-byte boundary it was correct to withhold 67
bytes. Does the same buffering happen if byte two rules out a delimiter?

Each 2 KiB payload contains 16 aligned 128-byte blocks. Plain blocks
contain only `x`. An early mismatch starts with CR followed by `X`.
A late mismatch starts with CRLF, two hyphens and all but the final
boundary byte, then `X`. The rest of each block contains `x`.
Use boundaries of 3 and 64 bytes with reads of 1, 4 and 32 bytes.

## Result

[Raw trials](prefix.jsonl), shared Linux x86-64, CPython 3.12.14. With
a 64-byte boundary and one-byte reads, each cell gives peak undelivered
payload bytes followed by estimated bytes joined across the upload.

| Input | Current Blood | Matching state | Body counter | Python peak |
| --- | ---: | ---: | ---: | ---: |
| Plain | 0 / 0 | 0 / 0 | 0 / 0 | 0 |
| Early mismatch | 67 / 37,520 | 1 / 32 | 1 / 32 | 1 |
| Late mismatch | 67 / 37,520 | 67 / 37,520 | 67 / 37,520 | 67 |

The current parser keeps a trailing CR and following bytes while the
suffix is shorter than the marker. The prototypes inspect the prefix and
release it as soon as the mismatch is known. After a late mismatch all
three adapters already paid the same concatenation cost.

For each payload read with a nonempty tail, count the length of the
adapter expression `_tail + data`. This estimates concatenation volume.
It excludes slicing, framing, callback storage and process memory.
There is no equivalent Python adapter counter. The untimed observation
also warms each parser. Timed runs then use the same callback accounting
as #34, with eight rotations per setting. All 576 timed uploads verified.

Less copying did not consistently raise throughput. At the one-byte early
mismatch above, median MiB/s was 0.424 for baseline Blood, 0.364 for
the state, 0.390 for the counter and 0.400 for Python. Keep the current
implementation. Next, try rejecting CR followed by a non-LF byte within
the baseline suffix scan. Require exact overlap behavior and compare the
extra scan cost on ordinary large reads before adoption.

## Reproduce

Use the [native build setup](../README.md) from the repository root.

```sh
sh native/build.sh
python -m unittest native.test_prefix
sh native/boundaries.sh --prefix > /tmp/prefix.jsonl
python -m native.boundary.report --prefix < /tmp/prefix.jsonl
```

Expect 18 settings. CI checks observed retention against the number of
whole reads in each possible suffix, including the zero-copy controls.
Timing is descriptive. If a future design changes retention, review and
update those expectations explicitly.
