# Does a compiler flag change multipart throughput?

![Compiled size and throughput at two files](compiler.png)

Keep the bridge, callbacks and [#30 fixtures](README.md#batching-native-events)
fixed. Change only the Blood build flags. The release build remains the
default. Use the [same Linux environment](README.md) from the repository
root to reproduce the comparison.

```sh
sh ci/compiler.sh
python -m ci.compiler > /tmp/compiler.jsonl
```

The [driver](../ci/compiler.py) copies the bridge source into temporary
directories. Each build runs in its own Python process so a cached shared
library cannot silently replace the requested profile. The normal checkout
library stays untouched. The smoke run builds every profile once and
checks each shape twice after warming up. The full run rotates the starting
profile across four passes. Every timed parse checks all 2 MiB of payload,
file order and completion after stopping the clock.

## Build and load costs

[16 builds and 960 timed uploads](compiler.jsonl), x86-64 Linux, shared
host, Blood 0.0.23, CPython 3.12.14. Build wall time includes staging and
linking inside [build.sh](build.sh). Peak RSS is the child high-water
mark from getrusage. Compiler and OS caches may be warm.

| Profile | Flags | Library bytes | Build ms | Build peak KiB |
|---|---|---:|---:|---:|
| dev | --dev | 300,680 | 757 | 160,388 |
| release | --release | 135,352 | 836 | 164,500 |
| opt3 | --release --opt 3 | 135,352 | 847 | 165,728 |
| optz | --release --opt z | 93,048 | 814 | 167,684 |

## Payload MiB/s by files and read size

Median of four rates. Each rate divides 2 MiB by the median of 15
durations. Timers include creating the parser, reading chunks, assembling
output and finalizing. These repeated-byte fixtures run in memory.
The raw data also records batch user and system CPU time, minor faults
and involuntary context switches including validation.

| Profile | 2 files, 4 KiB | 2 files, 64 KiB | 256 files, 4 KiB | 256 files, 64 KiB |
|---|---:|---:|---:|---:|
| dev | 564 | 1,745 | 417 | 736 |
| release | 1,117 | 8,088 | 695 | 1,660 |
| opt3 | 1,095 | 7,693 | 867 | 2,294 |
| optz | 1,018 | 4,073 | 667 | 1,412 |

The release and opt3 libraries had the **same SHA-256 across all eight
builds**. Their 38% throughput gap on 256 files at 64 KiB exposes run
variability. It cannot establish a flag advantage. The size profile
cut library bytes by 31% and delivered lower median throughput on every
shape here. Keep release and retest on a dedicated core with longer
sample windows before drawing smaller performance distinctions. The
benchmark does not cover HTTP, disk IO or any downstream AI processing.
