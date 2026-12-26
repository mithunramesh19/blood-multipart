"""Measure retained prefixes separately from the rotating timed trials."""
from itertools import product
import json
from statistics import median
import sys
from pathlib import Path

import python_multipart

from native.boundary.bench import fixture, load_factories, trial


def sample(length, kind, read):
    boundary, head, close, _, _ = fixture(2, length, False, read)
    prefix = {"plain": b"", "early": b"\rX", "late": b"\r\n--" + boundary[:-1] + b"X"}[kind]
    payload = prefix.ljust(128, b"x") * 16
    return boundary, head, close, payload, [payload[i:i + read] for i in range(0, len(payload), read)]


def measure(factory, args):
    boundary, head, close, payload, chunks = args
    data = bytearray()
    parser = factory(boundary, {"on_part_data": lambda b, i, j: data.extend(b[i:j])})
    parser.write(head)
    peak = joins = joined_bytes = total = 0
    for chunk in chunks:
        # In the Blood adapter write() concatenates _tail + data. Neither
        # the full suffix slice nor other allocations are charged here.
        if factory is not python_multipart.MultipartParser and parser._tail:
            joins += 1
            joined_bytes += len(parser._tail) + len(chunk)
        parser.write(chunk)
        total += len(chunk)
        peak = max(peak, total - len(data))
    parser.write(close)
    parser.finalize()
    if data != payload:
        raise ValueError("Payload changed")
    return dict(peak=peak, joins=joins, joined_bytes=joined_bytes)


def run(root):
    factories = load_factories(root)
    for length, kind, read in product((3, 64), ("plain", "early", "late"), (1, 4, 32)):
        args = sample(length, kind, read)
        retention = {k: measure(f, args) for k, f in factories.items()}
        # Python has no comparable adapter. Avoid presenting zero as a measurement.
        retention["python"] = {"peak": retention["python"]["peak"]}
        rates = {name: [] for name in factories}
        order = list(factories)
        for _ in range(8):
            for name in order:
                rate, peak = trial(factories[name], *args)
                if peak != retention[name]["peak"]:
                    raise ValueError("Retention changed between runs")
                rates[name].append(round(rate, 4))
            order = order[1:] + order[:1]
        yield dict(boundary=length, kind=kind, read=read, retention=retention,
                   median_mib_s={k: median(v) for k, v in rates.items()}, mib_s=rates)


if __name__ == "__main__":
    for row in run(Path(sys.argv[1])):
        print(json.dumps(row))
