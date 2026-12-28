# Does the parser matter inside FastAPI?

The same app runs with python-multipart and with Blood over real HTTP. Every reply is
checked against the files that were sent. A third server, `none`, does no parsing, so
it shows the most that any parser could win.

**These are "before" results.** They measure the package before its speed work, on one
shared 4-core machine, and will be replaced. Ratios above 1x favour Blood.

| Request, files hashed as they arrive | `MultipartParser` | `read_parts` | No parser |
|---|---:|---:|---:|
| One 2 MiB file | 1.10x | 1.11x | 1.19x |
| One 64 MiB file | 1.06x | 1.06x | 1.13x |
| 100 small files | 1.27x | 1.09x | 2.07x |
| 900 small files, mixed sizes | 1.30x | 1.12x | 2.26x |
| 900 files of 1 KiB | 1.61x | 1.14x | 7.52x |

An independent rerun of the 900 mixed files gave 1.20x and 1.05x.

- **Ordinary form route:** 1.01x to 1.05x for one file, 1.22x for 900 small files.
- **Slow connections:** no difference in time or server CPU.
- **Parser alone:** 2.6x on 900 small files, and about even when one big file arrives in packet-sized reads.
- **Noise:** python-multipart against itself gave 0.99x and 1.02x.

Storage results are left out until they are rerun, because the storage server ran out of memory.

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
