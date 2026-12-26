"""Compare synchronous callback ownership policies with identical multipart input."""
from hashlib import sha256
from itertools import permutations
import json
from statistics import median
from time import perf_counter_ns
import tracemalloc

from python_multipart import MultipartParser as Reference

from formats.pressure import BLOCKS, HEADER, SIZE, TRAILER
from native import MultipartParser

FACTORIES = {"python": Reference, "blood": MultipartParser}
MODES = {
    "slice": lambda b, a, z: b[a:z],
    "copy": lambda b, a, z: memoryview(b)[a:z].tobytes(),
    "view": lambda b, a, z: memoryview(b)[a:z],
}


def fixture(parts, read):
    payload = b"".join(BLOCKS)
    width = SIZE // parts
    body = b"\r\n".join(HEADER + payload[i:i + width] for i in range(0, SIZE, width)) + TRAILER
    reads = [body[i:i + read] for i in range(0, len(body), read)]
    return reads, ([width] * parts, sha256(payload).digest())


def feed(factory, reads, mode, consume):
    select = MODES[mode]
    sizes = []
    ends = done = copied = 0

    def data(buf, start, end):
        nonlocal copied
        piece = select(buf, start, end)
        sizes[-1] += len(piece)
        if type(piece) is bytes and piece is not buf:
            copied += len(piece)
        consume(piece)

    def end_part():
        nonlocal ends
        ends += 1

    def finish():
        nonlocal done
        done += 1

    parser = factory(b"bench", dict(on_part_begin=lambda: sizes.append(0),
                                    on_part_data=data, on_part_end=end_part, on_end=finish))
    try:
        for chunk in reads:
            parser.write(chunk)
        parser.finalize()
    finally:
        if factory is MultipartParser:
            parser.close()
    if ends != len(sizes) or done != 1:
        raise ValueError("Missing or repeated multipart completion")
    return sizes, copied


def verify(factory, reads, mode, expected):
    digest = sha256()
    sizes, copied = feed(factory, reads, mode, digest.update)
    if (sizes, digest.digest()) != expected:
        raise ValueError("Wrong bytes or part boundaries")
    return copied


def measure():
    for parts in (1, 256):
        for kib in (4, 64):
            reads, expected = fixture(parts, kib * 1024)
            for trial, modes in enumerate(permutations(MODES)):
                parsers = list(FACTORIES.items())
                if trial % 2:
                    parsers.reverse()
                for name, factory in parsers:
                    for mode in modes:
                        verify(factory, reads, mode, expected)
                        durations = []
                        for _ in range(7):
                            start = perf_counter_ns()
                            verify(factory, reads, mode, expected)
                            durations.append(perf_counter_ns() - start)
                        tracemalloc.start()
                        try:
                            copied = verify(factory, reads, mode, expected)
                            _, peak = tracemalloc.get_traced_memory()
                        finally:
                            tracemalloc.stop()
                        yield dict(parts=parts, read_kib=kib, parser=name, mode=mode, trial=trial,
                                   mib_s=2e9 / median(durations), copied_bytes=copied,
                                   peak_python_bytes=peak, times_ns=durations)


if __name__ == "__main__":
    for row in measure():
        print(json.dumps(row))
