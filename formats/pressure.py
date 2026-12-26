"""Threaded multipart sinks under a retained-payload budget. One row per Linux process."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import math
from random import Random
import resource
from time import perf_counter

from python_multipart import MultipartParser

MIB = 1024**2
SIZE = 2 * MIB
BUDGET = 4 * MIB
READ = 65536
HEADER = b'--bench\r\nContent-Disposition: form-data; name="f"; filename="input"\r\n\r\n'
TRAILER = b'\r\n--bench--\r\n'
BLOCKS = [Random(i).randbytes(READ) for i in range(SIZE // READ)]


def fixture(index):
    # Reuse immutable blocks, rotating to distinguish simultaneous requests.
    offset = index % len(BLOCKS)
    blocks = BLOCKS[offset:] + BLOCKS[:offset]
    digest = sha256()
    for block in blocks:
        digest.update(block)
    return [HEADER, *blocks, TRAILER], digest.digest()


def consume(parser, sink, chunks, expected):
    factory = MultipartParser
    if parser == "blood":
        from native import MultipartParser as factory
    events = []
    digest = sha256()
    retained = bytearray(SIZE) if sink == "buffer" else None
    count = 0

    def data(buf, start, end):
        nonlocal count
        view = memoryview(buf)[start:end]
        if retained is None:
            digest.update(view)
        else:
            memoryview(retained)[count:count + len(view)] = view
        count += len(view)

    reader = factory(b"bench", {
        "on_part_begin": lambda: events.append("begin"),
        "on_part_data": data,
        "on_part_end": lambda: events.append("end"),
        "on_end": lambda: events.append("done"),
    })
    try:
        for chunk in chunks:
            reader.write(chunk)
        reader.finalize()
    finally:
        if parser == "blood":
            reader.close()
    if retained is not None:
        digest.update(retained)
    if events != ["begin", "end", "done"] or count != SIZE or digest.digest() != expected:
        raise ValueError("Incomplete upload or incorrect payload")
    return count


def burst(parser, sink, requested, clients):
    workers = min(requested, BUDGET // SIZE) if sink == "buffer" else requested
    cases = [fixture(i) for i in range(min(clients, len(BLOCKS)))]
    consume(parser, sink, *cases[0])  # Load the bridge before timing.

    def run(i):
        admitted = perf_counter()
        size = consume(parser, sink, *cases[i % len(cases)])
        end = perf_counter()
        return size, end - admitted, end - start

    with ThreadPoolExecutor(max_workers=workers) as pool:
        start = perf_counter()
        sizes, service, completion = zip(*pool.map(run, range(clients)))
    elapsed = max(completion)

    def p95(samples):
        return sorted(samples)[math.ceil(0.95 * clients) - 1] * 1000

    return dict(parser=parser, sink=sink, clients=clients, requested=requested, workers=workers,
                bytes=sum(sizes), mib_s=sum(sizes) / MIB / elapsed,
                service_p95_ms=p95(service), completion_p95_ms=p95(completion),
                peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("parser", choices=("python", "blood"))
    args.add_argument("sink", choices=("buffer", "stream"))
    args.add_argument("workers", type=int, choices=(1, 2, 8))
    options = args.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (256 * MIB, 256 * MIB))
    print(json.dumps(burst(options.parser, options.sink, options.workers, 128)))
