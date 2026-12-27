# Does the uploaded file arrive intact?

Imagine you upload a photo and a caption. Your browser sends them together,
with special lines called *boundaries* that tell the server where each part
ends. This format is called a multipart upload.

The server can read the upload a little at a time so it doesn't have to keep
the whole photo in memory. But what if one read ends halfway through a
boundary? If the server mistakes the first half for part of the photo, it
adds extra bytes to the file. If it mistakes a similar pattern inside the
photo for a boundary, it cuts the file short.

We're building a multipart reader in Blood. Before we compare its speed and
memory use with Python's `python-multipart` library, we need to know that
both readers extract the same files and form fields.

## What the tests check

We give Python each sample upload in one piece, then read it again in
pieces of 1, 2, 7, 31 and 65,536 bytes. When we run Blood, we give it the
same samples at the same five sizes.

- **The contents must stay the same.** Reading `a` and then `bc` is fine if
  the original file contained `abc`. Adding, losing or changing a byte fails
  the check.
- **The parts must stay separate.** Each file or field must start and end in
  the right place. Its headers, which describe things like the field name
  and filename, must match in order and capitalization, including any duplicates.
- **An unfinished upload must fail.** Python can stop without reporting an
  error or confirming that the upload finished. We require Blood to reject
  those uploads so an application can avoid saving a partial file as complete.

These tests compare the bytes each reader reports. They don't send requests
over a network, turn field contents into text or save files to disk.

## Run the checks with Python

From the project root, use Python 3.11 or later in a virtual environment.

```sh
python3 -m pip install -r parity/requirements.txt
python3 -m unittest discover -s parity
python3 parity/check.py --oracle-only
```

The five tests check the comparison code and sample uploads. One reads a
text field and a file one byte at a time and checks that each keeps its own
headers and contents. The `--oracle-only` command
checks whether Python gives the same result for all five read sizes.
With 47 samples, expect **235/235 checks passed**. The three messages about
unfinished uploads are expected. These commands don't run Blood.

## What runs on GitHub

GitHub Actions runs two checks on pull requests and pushes to `main`.
The first runs the Python commands above. The second builds the Blood reader
and compares it with Python on all 235 combinations of sample and read size.

The reader currently lives on a separate branch. The [workflow](../.github/workflows/parity.yml)
uses [a fixed version of the reader](https://github.com/mithunramesh19/blood-multipart/tree/a61b2d5082a55aecbf9288c2edd53d14f04e532e)
and Blood 0.0.23. Changes to that branch won't affect these results until
we update the workflow.

## Compare Blood with Python

To reproduce CI from a full clone, install [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23)
and Clang 16 or newer. From the repository root, build the pinned reader
in a separate worktree so your checkout stays on the test branch.

```sh
git worktree add --detach ../multipart-reader a61b2d5082a55aecbf9288c2edd53d14f04e532e
(cd ../multipart-reader && blood build --release -o blood-multipart)
python3 parity/check.py ../multipart-reader/blood-multipart
```

If you already have the binary in the repository root, run this instead.

```sh
python3 parity/check.py ./blood-multipart
```

The script names the sample and read size for each failure. For example,
`chunk=1` means the reader received one byte at a time.

### How the script talks to Blood

The script sends the upload through standard input. It passes two arguments
to the program, the boundary string without the two leading hyphens and the
number of bytes to read at a time.

On success, the program exits with code 0 and prints one line for each event.
It writes header names, header values and file or field contents as hexadecimal
pairs so even bytes that can't be printed as text can be compared.

| Output | Meaning |
| --- | --- |
| `P` | A file or field starts. |
| `H <key-hex> <value-hex>` | The reader found a header with this name and value. |
| `D <hex>` | These bytes belong to the current file or field. |
| `E` | The current file or field ends. |
| `F` | The entire upload is complete. |

### Try a complete upload and a truncated one

Run these commands from the directory containing the binary
(`cd ../multipart-reader` if you followed the build steps above).
The last command deliberately sends an incomplete closing delimiter.

```sh
printf '%b' '--edge\r\n\r\nabc\r\n--edge--' | ./blood-multipart edge 64
printf '%b' '--edge\r\n\r\nabc\r\n--edge--' | ./blood-multipart edge 11
printf '%b' '--edge\r\n\r\nabc\r\n--edge-' | ./blood-multipart edge 11 || echo "exit $?"
```

| Input | Observed events, one per output line | Exit |
| --- | --- | --- |
| Complete, 64-byte reads | `P` → `D 616263` → `E` → `F` | 0 |
| Complete, 11-byte reads | `P` → `D 61` → `D 6263` → `E` → `F` | 0 |
| Missing the last hyphen, 11-byte reads | `P` → `D 61` → `D 6263` | 1 |

All three runs emit `abc` (hex `61 62 63`). The first two agree because the
script joins adjacent data events. The third emits every payload byte too,
but the reader never confirms completion. A consumer that saves the upload
as soon as it sees `abc` would miss the error.

These two read sizes illustrate the trace format outside the automated matrix.

For invalid or unfinished uploads, Blood must exit with code 1 without
printing `F`. The script ignores any parts Blood reported before the error
and the exact position where it stopped.

## Where the samples come from

We copied 35 sample uploads (the `.http` files) and the Apache 2.0 license
from [python-multipart 0.0.37](https://pypi.org/project/python-multipart/0.0.37/#files)
by Andrew Dunham and contributors. The copies in `fixtures/` are unchanged.

We added 12 cases. One includes all 256 possible byte values and patterns
that look like boundaries. Five cover a missing final hyphen, a missing
blank line after the headers, empty input, a stray line break in a header
value and repeated headers.

The last six cases check what happens when a header line is 4,224 or 4,225
bytes long, when a part has eight or nine headers, and when a boundary is
followed by 5,000 spaces or invalid padding.

### How to verify the original samples

The SHA-256 checksum of the source archive is
`fb853e2f2e160cd6139a296c638bb656ab78c5fd37ae07b73e50801b7d936808`.

For 34 samples, the first line of the matching YAML file gives the boundary
we recorded in [boundaries.json](fixtures/boundaries.json). For the remaining
sample, `single_field_blocks`, python-multipart runs a separate test called
`test_feed_blocks`. We use the same boundary it specifies, the word `boundary`.
