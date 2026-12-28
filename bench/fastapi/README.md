# Does the parser matter inside FastAPI?

The same app runs with python-multipart and with Blood over real HTTP. Every reply is
checked against the files that were sent. A third server, `none`, does no parsing, so
it shows the most that any parser could win.

Measured on commit 9252bc6, on one shared 4-core machine, 8 rounds each. Ratios are
python-multipart's time divided by Blood's, so above 1x favours Blood.

| Files hashed as they arrive | `MultipartParser` | `read_parts` | No parser |
|---|---:|---:|---:|
| One 256 KiB file | 1.03x | 1.08x | 1.28x |
| One 2 MiB file | 1.07x | 1.09x | 1.15x |
| One 64 MiB file | 1.06x | 1.07x | 1.15x |
| One 64 MiB CSV file | 1.08x | 1.09x | 1.15x |
| 10 small files, mixed sizes | 1.20x | 1.29x | 1.72x |
| 100 small files, mixed sizes | 1.37x | 1.39x | 2.12x |
| 900 small files, mixed sizes | 1.41x | 1.40x | 2.22x |
| 900 files of 1 KiB | 1.95x | 1.97x | 8.21x |

An independent rerun with `read_parts` gave 1.35x for the 900 mixed files, 2.05x for the
1 KiB files, 1.08x for the CSV file and no difference for the 256 KiB file.

Where it matters less, or not at all:

- **Sending files on to S3-style storage: no gain.** 1.00x for one 64 MiB file with storage 5 ms away, and 1.00x for 100 small files.
- **Slow connections:** the upload takes the same time. The server uses 1.1x to 1.2x less CPU.
- **Ordinary form route:** 1.01x to 1.05x for one file, 1.32x for 900 mixed files.
- **32 clients at once:** 1.11x for 2 MiB files, 1.41x for 100 small files.
- **Memory:** the same.
- **Noise:** python-multipart against itself gave 1.00x to 1.02x, and 0.98x (0.76 to 1.17) for one 256 KiB file, so gains on that row mean nothing.

The parser alone, with no request around it, is 4.2x faster on the 900 mixed files at 64 KiB
reads. Most of a request is receiving and hashing, which no parser changes. Both apps
collect each part's headers. An app that ignores them makes python-multipart 5% to 13% faster.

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
about five times slower with a two-character one, which makes Blood look better than it is.
