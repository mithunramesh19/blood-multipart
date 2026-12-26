"""Compare temporary builds on verified one-file uploads, with equal chunking."""
from importlib.util import module_from_spec, spec_from_file_location
from itertools import product
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns
import unittest

import python_multipart
from native.test_boundaries import check_cases


def fixture(kib, length, near, read):
    boundary = b"A" * length
    head = b'--' + boundary + b'\r\nContent-Disposition: form-data; name="file"; filename="a"\r\n\r\n'
    close = b"\r\n--" + boundary + b"--"
    # Leave a near match at every 1 KiB block edge. The next byte breaks it.
    suffix = b"\r\n--" + boundary[:-1] if near else b""
    payload = suffix.rjust(1024, b"x") * kib
    return boundary, head, close, payload, [payload[i:i + read] for i in range(0, len(payload), read)]


def trial(factory, boundary, head, close, payload, chunks):
    data = bytearray()
    events = []
    callbacks = {
        "on_part_begin": lambda: events.append("begin"),
        "on_part_data": lambda b, i, j: data.extend(b[i:j]),
        "on_part_end": lambda: events.append("finish"),
        "on_end": lambda: events.append("end"),
    }
    peak = received = 0
    start = perf_counter_ns()
    parser = factory(boundary, callbacks)
    parser.write(head)
    for chunk in chunks:
        parser.write(chunk)
        received += len(chunk)
        peak = max(peak, received - len(data))
    parser.write(close)
    parser.finalize()
    elapsed = perf_counter_ns() - start
    if data != payload or events != ["begin", "finish", "end"]:
        raise ValueError("Wrong payload or completion")
    return len(payload) * 1e9 / elapsed / 2**20, peak


def load_factories(root):
    if python_multipart.__version__ != "0.0.37":
        raise ValueError("Use the pinned python-multipart version")
    factories = {"python": python_multipart.MultipartParser}
    for mode in ("baseline", "state", "counter"):
        spec = spec_from_file_location(mode, root / mode / "native/__init__.py")
        adapter = module_from_spec(spec)
        spec.loader.exec_module(adapter)
        factories[mode] = adapter.MultipartParser
    for factory in factories.values():
        check_cases(unittest.TestCase(), factory)
    return factories


def run(root):
    factories = load_factories(root)
    for kib, length, near, read in product((16, 1024), (3, 64), (False, True), (1024, 16384)):
        args = fixture(kib, length, near, read)
        for factory in factories.values():
            trial(factory, *args)
        rates = {name: [] for name in factories}
        peaks = {}
        order = list(factories)
        for _ in range(8):
            for name in order:
                rate, peak = trial(factories[name], *args)
                rates[name].append(round(rate, 3))
                if peaks.setdefault(name, peak) != peak:
                    raise ValueError("Buffering changed across repeated uploads")
            order = order[1:] + order[:1]
        yield dict(kib=kib, boundary=length, near=near, read=read, peaks=peaks,
                   median_mib_s={k: median(v) for k, v in rates.items()}, mib_s=rates)


if __name__ == "__main__":
    for row in run(Path(sys.argv[1])):
        print(json.dumps(row))
