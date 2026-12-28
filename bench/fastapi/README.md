# Does the parser matter inside FastAPI?

The same app runs with python-multipart and with Blood over real HTTP. Every reply is
checked against the files that were sent. A third server, `none`, does no parsing, so
it shows the most that any parser could win.

Measured on commit c40cb62, on one shared 4-core machine with the server on one core, with 8
rounds each (6 for the 32 clients and for forms sent to storage, 5 for slow connections). Ratios are python-multipart's time divided by Blood's, so above 1x favours Blood.

| Files hashed as they arrive | `MultipartParser` | `read_parts` | No parser |
|---|---:|---:|---:|
| One 2 MiB file | 1.07x | 1.07x | 1.17x |
| One 64 MiB file | 1.06x | 1.06x | 1.12x |
| One 64 MiB CSV file | 1.11x | 1.11x | 1.18x |
| 10 small files, mixed sizes | 1.18x | 1.29x | 1.53x |
| 100 small files, mixed sizes | 1.30x | 1.38x | 2.00x |
| 900 small files, mixed sizes | 1.45x | 1.45x | 2.20x |
| 900 files of 1 KiB | 1.96x | 2.13x | 8.01x |
| 32 clients at once, 200 small files each | 1.43x | 1.49x | 2.34x |

One 256 KiB file is left out: python-multipart against itself ranged from 0.76x to 1.17x there.
On every other body tested against itself it stayed between 0.96x and 1.04x.

The package got bug fixes after that. The main cases were measured again with 10 rounds on
a51e447, cd37ddc and 029d4e6 (`results/<commit>`), and did not change. On 029d4e6: 1.43x for
the 900 mixed files, 1.40x for 100, 1.08x for one 64 MiB file and 1.48x for 32 clients. The
cut-off counts below are identical. Storage was last measured on cd37ddc. A second session
repeated the main cases on 029d4e6: 1.38x, 1.40x, 1.03x and 1.44x, in the same order.

Run the `busy` suite after any change to `streaming.py`. A version between those commits was
12% to 17% slower with 32 clients, and uploads sent one at a time did not show it.

**The checks by a second session** used other machines and scripts, on c40cb62: 1.45x for the
900 mixed files, and 1.5x to 1.9x for 32 clients with a server on three cores. The gain depends on
how the Python app is written. The python-multipart app here collects each part's headers, and one that ignores
them is 5% to 13% faster.

Where it matters less, or not at all:

- **Sending files on to S3-style storage: no gain.** 0.98x to 1.01x across all runs, for one 64 MiB file and for 100 small files. The 0.98x was Blood 2%
  behind over 10 rounds, and 20 more rounds gave 1.00x. The 100 small files gain 1.38x without storage.
- **Slow connections:** the upload takes the same time. The server uses 1.1x to 1.2x less CPU.
- **Ordinary form route:** 1.02x to 1.06x for one file, 1.38x for 900 mixed files.
- **Memory:** about the same.

The parser alone (`MultipartParser`, with no request around it) is 4.2x faster here on the 900 mixed files at
64 KiB reads, and 3.4x in the second session's run. Most of a request is receiving and hashing,
which no parser changes.

## Uploads that are cut short

`cutoff.py` cuts one three-file upload at every byte and sends each piece as a complete
request. This counts the replies of 200 with files missing.

| How the route reads its files | python-multipart | Blood |
|---|---:|---:|
| `request.form()` | 1,110 of 1,113 | 0 |
| `files: list[UploadFile]` | 712 of 1,113 | 0 |
| Three separate required files | 0 | 0 |

If the connection drops, the server notices with either parser. An app that calls
python-multipart directly can add the same check, as `events()` in `app.py` does.

## Run it

You need Linux with at least four cores and a built package (`sh python/build.sh`).

```sh
pip install -r bench/fastapi/requirements.txt
python -m unittest bench/fastapi/test_bench.py
python bench/fastapi/run.py stream --parsers python,blood,blood-parts,none > stream.jsonl
python bench/fastapi/report.py stream.jsonl
PYTHONPATH=python PARSER=python python bench/fastapi/cutoff.py
```

The `store` suites also need an S3-compatible server with an `uploads` bucket. `storage.py`
puts a delay in front of it. Use a boundary as long as a browser's: python-multipart is
three to five times slower with a two-character one, which makes Blood look better than it is.
