"""Compare two small HTTP upload servers, one per parser, on a private loopback port.

Prints one JSON line per trial. Pass saved lines to --report for a table.
"""
import argparse
import contextlib
import hashlib
import json
import math
import platform
import random
import select
import socket
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

from pyworker import BOUNDARY

HERE = Path(__file__).resolve().parent
PARSERS = {
    "blood": [str(HERE / "worker")],
    "python": [sys.executable, str(HERE / "pyworker.py")],
}
# Past four clients, uploads only queue and the client uses up the processor time.
CLIENTS = (1, 4)
WORKERS = 4
ROUNDS = 5
SECONDS = .6
MIB = 1 << 20
# How many files share how many bytes. Files hold random bytes unless noted.
PROFILES = {
    "one": (1, MIB),
    "repeats": (1, MIB),  # the letter x, over and over
    "near": (1, MIB),     # every 4 KiB starts a boundary that fails at its last byte
    "sixteen": (16, MIB),
    "medium": (128, MIB),
    "folder": (500, MIB),
    "batch": (1024, MIB),
    "mixed": (500, 8 * MIB),  # from under 100 bytes to over 100 KiB
    "large": (1, 32 * MIB),
}


def file_sizes(profile):
    count, total = PROFILES[profile]
    if profile != "mixed":
        # Spread the remainder so sizes differ by at most one byte.
        return [total // count + (i < total % count) for i in range(count)]
    # Like a real folder: many small files and a few big ones.
    rng = random.Random(500)
    weights = [rng.lognormvariate(0, 1.7) for _ in range(count)]
    sizes = [int(total * w / sum(weights)) for w in weights]
    sizes[0] += total - sum(sizes)
    return sizes


def fixture(profile):
    """Return the multipart body, its number of file bytes and their SHA-256."""
    total = PROFILES[profile][1]
    if profile == "repeats":
        content = b"x" * total
    elif profile == "near":
        content = (b"\r\n--" + BOUNDARY[:-1] + b"?").ljust(4096, b"x") * (total // 4096)
    else:
        content = random.Random(1).randbytes(total)
    body = bytearray()
    start = 0
    for i, size in enumerate(file_sizes(profile)):
        body += b"--" + BOUNDARY + (f'\r\nContent-Disposition: form-data; name="files"; filename="part-{i}.bin"\r\n'
                                    "Content-Type: application/octet-stream\r\n\r\n").encode()
        body += content[start:start + size] + b"\r\n"
        start += size
    body += b"--" + BOUNDARY + b"--\r\n"
    return bytes(body), total, hashlib.sha256(content).hexdigest()


def http_request(body):
    return (b"POST /upload HTTP/1.1\r\nHost: localhost\r\n"
            b"Content-Type: multipart/form-data; boundary=" + BOUNDARY + b"\r\n"
            b"Content-Length: %d\r\nConnection: close\r\n\r\n" % len(body)) + body


def check_response(response, expected):
    headers, _, payload = response.partition(b"\r\n\r\n")
    if not headers.startswith(b"HTTP/1.1 200 ") or payload != str(expected).encode():
        raise ValueError(f"Worker returned unexpected result: {response[:120]!r}")


@contextlib.contextmanager
def pool(engine, chunk, workers=WORKERS):
    """Start workers that share one listening socket. Never expose them to a network."""
    parser, _, discard = engine.partition(" ")
    command = [*PARSERS[parser], str(chunk), *([discard] if discard else [])]
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(256)
        procs = []
        try:
            for _ in range(workers):
                procs.append(subprocess.Popen(command, stdin=listener, stdout=subprocess.PIPE))
            for proc in procs:
                if not select.select([proc.stdout], [], [], 10)[0] or proc.stdout.readline() != b"READY\n":
                    raise RuntimeError(f"{engine} worker failed to start")
            yield listener.getsockname(), procs
        finally:
            for proc in procs:
                proc.kill()
                proc.wait()
                proc.stdout.close()


def upload(address, request, expected, nodelay):
    with socket.create_connection(address, timeout=30) as sock:
        if nodelay:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(request)
        response = bytearray()
        while data := sock.recv(1024):
            response += data
    check_response(response, expected)


def traffic(address, request, expected, clients, seconds, nodelay):
    """Each client uploads again as soon as it is answered, until time is up.

    Clients are threads, because a single-threaded client held back the faster
    servers. Compare a result with the discard servers: where they are no faster,
    the client is the limit, not the parser.
    """
    latencies = []
    errors = []
    start = time.perf_counter()

    def client():
        try:
            while (begin := time.perf_counter()) < start + seconds:
                upload(address, request, expected, nodelay)
                latencies.append((time.perf_counter() - begin) * 1000)
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=client) for _ in range(clients)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if errors:
        raise errors[0]
    return time.perf_counter() - start, sorted(latencies)


def cpu_seconds(procs):
    return sum(int(Path(f"/proc/{p.pid}/schedstat").read_text().split()[0]) for p in procs) / 1e9


def percentile(ordered, share):
    return ordered[math.ceil(share * len(ordered)) - 1]


def run(profile, chunk, nodelay, clients=CLIENTS, rounds=ROUNDS, seconds=SECONDS):
    body, payload, _ = fixture(profile)
    request = http_request(body)
    # The discard servers receive the same upload without parsing it.
    expected = {"blood": payload, "python": payload, "blood discard": len(body), "python discard": len(body)}
    with contextlib.ExitStack() as stack:
        pools = {name: stack.enter_context(pool(name, chunk)) for name in expected}
        for name, (address, _) in pools.items():
            traffic(address, request, expected[name], 8, .1, nodelay)
        for index, level in enumerate(clients):
            for r in range(rounds):
                # Alternate which server goes first.
                for name in (reversed(pools) if (r + index) % 2 else pools):
                    address, procs = pools[name]
                    before = cpu_seconds(procs)
                    elapsed, latencies = traffic(address, request, expected[name], level, seconds, nodelay)
                    cpu = cpu_seconds(procs) - before
                    mib = len(latencies) * payload / MIB
                    yield dict(profile=profile, files=PROFILES[profile][0], mib=payload // MIB, chunk=chunk,
                               nodelay=nodelay, clients=level, round=r + 1, engine=name,
                               python=platform.python_version(), requests=len(latencies),
                               seconds=round(elapsed, 3), mibps=round(mib / elapsed, 1),
                               cpuMsPerMiB=round(1000 * cpu / mib, 4),
                               p50ms=round(statistics.median(latencies), 3),
                               p95ms=round(percentile(latencies, .95), 3))


def report(trials):
    """One table row per setting. Ratios compare the two parsers within each round."""
    groups = {}
    for t in trials:
        key = t["profile"], t["files"], t["mib"], t["chunk"], t["nodelay"], t["clients"]
        groups.setdefault(key, {}).setdefault(t["engine"], []).append(t)
    lines = ["| Profile | Files | Total MiB | Read KiB | No-delay | Clients | Python MiB/s | Blood MiB/s | Blood / Python (range) "
             "| Python CPU ms/MiB | Blood CPU ms/MiB | No parsing, Python MiB/s | No parsing, Blood MiB/s |",
             "|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for (profile, files, mib, chunk, nodelay, clients), engines in groups.items():
        def median(name, field):
            return statistics.median(t[field] for t in engines[name])
        python, blood = (sorted(engines[name], key=lambda t: t["round"]) for name in ("python", "blood"))
        ratios = [b["mibps"] / p["mibps"] for p, b in zip(python, blood, strict=True)]
        lines.append(f"| {profile} | {files} | {mib} | {chunk // 1024} | {'on' if nodelay else 'off'} | {clients} "
                     f"| {median('python', 'mibps'):.0f} | {median('blood', 'mibps'):.0f} "
                     f"| **{statistics.median(ratios):.2f}x** ({min(ratios):.2f}–{max(ratios):.2f}) "
                     f"| {median('python', 'cpuMsPerMiB'):.2f} | {median('blood', 'cpuMsPerMiB'):.2f} "
                     f"| {median('python discard', 'mibps'):.0f} | {median('blood discard', 'mibps'):.0f} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("profiles", nargs="*", help=f"any of {', '.join(PROFILES)} (default: all)")
    parser.add_argument("--clients", type=int, nargs="+", default=CLIENTS)
    parser.add_argument("--chunk", type=int, choices=[4096, 65536], default=65536, help="largest read, in bytes")
    parser.add_argument("--nagle", action="store_true", help="leave the client's no-delay setting off")
    parser.add_argument("--smoke", action="store_true", help="one short round, to check that everything runs")
    parser.add_argument("--report", action="store_true", help="read saved lines from stdin and print a table")
    args = parser.parse_args()
    if unknown := set(args.profiles) - set(PROFILES):
        parser.error(f"unknown profile: {', '.join(sorted(unknown))}")
    if args.report:
        print(report([json.loads(line) for line in sys.stdin]))
        return
    quick = dict(rounds=1, seconds=.05) if args.smoke else {}
    for profile in args.profiles or PROFILES:
        for row in run(profile, args.chunk, not args.nagle, clients=args.clients, **quick):
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
