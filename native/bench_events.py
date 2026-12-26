"""Run with python -m native.bench_events /path/to/trusted/baseline-worktree."""
from importlib.util import module_from_spec, spec_from_file_location
from itertools import permutations
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

import python_multipart
from native import MultipartParser


def fixture(parts, read):
    payloads = [bytes([i]) * (2**21 // parts) for i in range(parts)]
    body = b"".join(b'--events\r\nContent-Disposition: form-data; name="file"; '
                    b'filename="input"\r\nContent-Type: application/octet-stream\r\n\r\n'
                    + payload + b'\r\n' for payload in payloads) + b'--events--\r\n'
    return payloads, [body[i:i + read] for i in range(0, len(body), read)]


def trial(factory, payloads, chunks):
    output = []
    callbacks = {
        "on_part_begin": lambda: output.append(bytearray()),
        "on_part_data": lambda data, start, end: output[-1].extend(data[start:end]),
        "on_end": lambda: output.append(None),
    }
    start = perf_counter_ns()
    parser = factory(b"events", callbacks)
    for chunk in chunks:
        parser.write(chunk)
    parser.finalize()
    elapsed = perf_counter_ns() - start
    if output != [*payloads, None]:
        raise ValueError("Wrong content, part order or incomplete upload")
    return elapsed / 1e6


def main(baseline):
    expected = "e862c43b50eb9f7e28a37562b13222e0f710f9df"
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=baseline, text=True)
    changes = subprocess.check_output(["git", "status", "--porcelain"], cwd=baseline)
    if revision.strip() != expected or changes:
        raise ValueError(f"Expected a clean baseline worktree at {expected}")
    if python_multipart.__version__ != "0.0.37":
        raise ValueError("Install the pinned python-multipart from parity/requirements.txt")
    spec = spec_from_file_location("baseline", baseline / "native/__init__.py")
    old = module_from_spec(spec)
    spec.loader.exec_module(old)
    factories = {"python": python_multipart.MultipartParser, "original": old.MultipartParser,
                 "batch": MultipartParser}
    for parts in (2, 256):
        for kib in (4, 64):
            payloads, chunks = fixture(parts, kib * 1024)
            for factory in factories.values():
                trial(factory, payloads, chunks)
            for order in permutations(factories):
                times = {name: median(trial(factories[name], payloads, chunks)
                                      for _ in range(5)) for name in order}
                print(json.dumps(dict(parts=parts, kib=kib, median_ms=times)))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
