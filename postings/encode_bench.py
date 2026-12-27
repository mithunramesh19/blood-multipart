"""Cross native encoding with native inversion. One Linux process per observation."""
import argparse
import json
from resource import RUSAGE_SELF, getrusage
import subprocess
import sys
from time import perf_counter_ns, process_time_ns

from postings import encoder, index
from search.heldout import corpus, split

ARMS = ("python-python", "blood-python", "blood-blood", "python-blood")


def probe(arm):
    docs, _ = corpus()
    texts = [d[a:b] for d in docs for a, b in split(d, 128, 32, True)]
    encoding, inversion = arm.split("-")
    encode = encoder.encode if encoding == "blood" else index.encode
    build = index.native("release") if inversion == "blood" else index.python_index
    encode(["warmup"])
    cpu = process_time_ns()
    start = perf_counter_ns()
    vocab, pairs = encode(texts)
    encoded = perf_counter_ns()
    postings = build(pairs, len(vocab))
    end = perf_counter_ns()
    cpu_ms = (process_time_ns() - cpu) / 1e6
    peak = getrusage(RUSAGE_SELF).ru_maxrss

    expected, stream = index.encode(texts)
    if list(vocab.items()) != list(expected.items()) or pairs != stream:
        raise ValueError("Vocabulary or token pairs changed")
    lookup = postings if inversion == "blood" else postings.__getitem__
    for i, ids in enumerate(index.python_index(stream, len(expected))):
        if list(lookup(i)) != ids:
            raise ValueError("Inverted index changed")
    return dict(encoder=encoding, inversion=inversion, passages=len(texts),
                terms=len(vocab), pairs=len(pairs)//2, encode_ms=(encoded-start)/1e6,
                invert_ms=(end-encoded)/1e6, total_ms=(end-start)/1e6,
                cpu_ms=cpu_ms, peak_rss_kib=peak)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe", choices=ARMS)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if args.probe:
        print(json.dumps(probe(args.probe)))
    else:
        for trial in range(1 if args.smoke else 8):
            i = trial % len(ARMS)
            for arm in ARMS[i:] + ARMS[:i]:
                cmd = [sys.executable, "-m", "postings.encode_bench", "--probe", arm]
                print(json.dumps(dict(trial=trial, **json.loads(subprocess.check_output(cmd)))), flush=True)
