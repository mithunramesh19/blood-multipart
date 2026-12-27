# What if Blood also builds the vocabulary?

![Build time falls as peak memory rises](encoding.png)

[Building the inverted index](README.md) left most of the cost in Python
word extraction. The [new encoder](encoder.py) preserves the Python API.
Every term gets a dense integer ID at first appearance. Each passage
emits one pair per distinct term, in first occurrence order.

## Why this token format?

We reviewed three Blood projects on GitHub before writing the kernel.
[Platelet](https://github.com/bansalarnav/platelet/tree/875dcd4396880dcb03ab96aca51062c9f803bee9)
checks parity against Hugging Face tokenizers.
[blood-tokenizers](https://github.com/0xZKnw/blood-tokenizers/tree/90b2839eb804211cb8bf8a1234f7e41e1cc83cc7)
specifies a bounded set of supported model formats.
[bigatoken](https://github.com/bhavnicksm/bigatoken/tree/f6dc24374d120cdc4921c7579516707d327131d0)
targets high-throughput byte-level BPE.
All three address model vocabularies. Subword units would change our
exact word matches. Our vocabulary belongs to the current collection.
We retained the parity principle and wrote a separate kernel without
vendoring any of those projects. The QA model still uses its own tokenizer.

## How Blood helps

1. Python replaces embedded NUL with a space, joins passages with a NUL
   and casefolds the full text. Python's regex engine maps non-ASCII
   non-word characters to spaces. This keeps the Unicode behavior tied
   to the same interpreter as the reference.
2. The [Blood scanner](kernel/encoder.blood) sees ASCII letters, digits
   and underscores as word bytes. Every remaining high byte belongs to
   a UTF-8 word character. NUL advances the passage ID, even for empty
   passages.
3. Open addressing finds the first matching word or a free slot. Byte
   comparisons resolve hash collisions. The last passage ID for each
   term suppresses duplicates. Two output arrays hold vocabulary spans
   and integer pairs. If one fills, Python doubles its capacity and
   retries. Python decodes only distinct vocabulary spans.
4. The [inversion kernel](kernel/postings.blood) or Python lists can now
   consume exactly the same integer pairs.

## Measure all four combinations

[32 fresh Linux processes](encoding.jsonl) on shared x86-64 hardware,
CPython 3.12 and Blood 0.0.23. Each row gives medians across eight trials
with rotating engine order. Wall and CPU times are milliseconds.

| Encoder | Inverter | Encode | Invert | Total wall | Total CPU | Peak RSS KiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Python | Python | 136.97 | 28.10 | 163.54 | 163.55 | 39,020 |
| Python | Blood | 127.91 | 2.06 | 129.98 | 129.02 | 41,014 |
| Blood | Python | 67.44 | 22.39 | 91.90 | 91.90 | 55,882 |
| Blood | Blood | 82.04 | 1.18 | 83.24 | 83.24 | 55,784 |

With Blood inversion fixed, the native encoder won seven of eight
comparisons, with a median paired speedup of 1.42×. Enabling both stages
beat both Python stages eight times. The median of individual trial ratios
was 2.45×. The ratio of the two total wall medians was 1.96×. These differ
because of variability. Each column has its own median.

The cost is higher memory use. Median process peak grew by about 16 MiB
across the two extreme configurations. RSS includes interpreter and
corpus setup. Whole-corpus strings, scratch slots and output buffers can
overlap in memory. A future version should compare bounded batches with
the same vocabulary order.

The [timer](encode_bench.py) starts with 2,650 already split passages
after library loading and a one-word warmup. It includes normalization,
UTF-8 conversion, allocations, ID assignment, materializing the vocabulary
and building postings. Every run checks the ordered 23,035 terms, 229,798
pairs and every posting against Python after timing. This says nothing
about ranked retrieval or inference latency.

## Reproduce

Follow the [postings setup](README.md#reproduce), with the SQuAD files
in `QA_DIR`. From the repository root run

```sh
sh postings/check_encoding.sh
python -m postings.encode_bench > /tmp/encoding.jsonl
```

The smoke test crosses all four engines once. Unit tests check empty
passages, repeated words, embedded NULs, Unicode casefold expansions,
surrogates, mixed scripts and output retries.
