"""Compare two small HTTP upload servers, one per parser, on a private loopback port.

Each run sends the same 1 MiB of text, cut into a chosen number of files.
It prints one JSON line per trial. Pass saved lines to --report for a table.
"""
import argparse
import asyncio
import contextlib
import hashlib
import json
import math
import os
import platform
import select
import socket
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMANDS = {
    "blood": [str(HERE / "worker")],
    "python": [sys.executable, str(HERE / "pyworker.py")],
}
CLIENTS = (1, 10, 50, 100)
WORKERS = 4
ROUNDS = 5
MIB = 1 << 20
BOUNDARY = "upload-demo"
FILE_COUNTS = {"one": 1, "near": 1, "sixteen": 16, "medium": 128, "folder": 500, "batch": 1024}


def fixture(profile):
    """Return the multipart body and the SHA-256 of the file bytes inside it."""
    count = FILE_COUNTS[profile]
    # "near" starts every 4 KiB of one file with a boundary that fails at its last byte.
    text = (f"\r\n--{BOUNDARY[:-1]}X".encode().ljust(4096, b"x") * 256
            if profile == "near" else b"x" * MIB)
    body = bytearray()
    start = 0
    for i in range(count):
        # Spread the remainder so file sizes differ by at most one byte.
        end = start + MIB // count + (i < MIB % count)
        body += (f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="files"; filename="part-{i}.txt"\r\n'
                 "Content-Type: text/plain; charset=utf-8\r\n\r\n").encode()
        body += text[start:end] + b"\r\n"
        start = end
    body += f"--{BOUNDARY}--\r\n".encode()
    return bytes(body), hashlib.sha256(text).hexdigest()


def http_request(body):
    return (f"POST /upload HTTP/1.1\r\nHost: localhost\r\n"
            f"Content-Type: multipart/form-data; boundary={BOUNDARY}\r\n"
            f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n").encode() + body


def check_response(response):
    headers, _, payload = response.partition(b"\r\n\r\n")
    if not headers.startswith(b"HTTP/1.1 200 ") or payload != str(MIB).encode():
        raise ValueError(f"Worker returned unexpected result: {response[:120]!r}")


@contextlib.contextmanager
def pool(engine, chunk, workers=WORKERS):
    """Start workers that share one listening socket. Never expose them to a network."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(256)
        procs = []
        try:
            for _ in range(workers):
                procs.append(subprocess.Popen([*COMMANDS[engine], str(chunk)],
                                              stdin=listener, stdout=subprocess.PIPE))
            for proc in procs:
                if not select.select([proc.stdout], [], [], 10)[0] or proc.stdout.readline() != b"READY\n":
                    raise RuntimeError(f"{engine} worker failed to start")
            yield listener.getsockname(), procs
        finally:
            for proc in procs:
                proc.kill()
                proc.wait()
                proc.stdout.close()


async def traffic(address, source, clients, count, nodelay):
    """Each client sends its next upload as soon as the last one is answered."""
    loop = asyncio.get_running_loop()
    latencies = []
    jobs = iter(range(count))

    async def client():
        for _ in jobs:
            start = time.perf_counter()
            with socket.socket() as sock:
                sock.setblocking(False)
                if nodelay:
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                await loop.sock_connect(sock, address)
                # sendfile keeps the client cheap. The explicit offset lets
                # concurrent clients share one memory-backed file.
                await loop.sock_sendfile(sock, source, offset=0, fallback=False)
                response = bytearray()
                while data := await loop.sock_recv(sock, 1024):
                    response += data
                check_response(response)
            latencies.append((time.perf_counter() - start) * 1000)

    start = time.perf_counter()
    async with asyncio.timeout(90), asyncio.TaskGroup() as group:
        for _ in range(clients):
            group.create_task(client())
    return time.perf_counter() - start, sorted(latencies)


def memory(procs):
    """Resident MiB summed over the workers, counting shared pages once per worker."""
    total = 0
    for proc in procs:
        rollup = Path(f"/proc/{proc.pid}/smaps_rollup").read_text()
        total += next(int(line.split()[1]) for line in rollup.splitlines() if line.startswith("Rss:"))
    return total / 1024


def cpu_seconds(procs):
    return sum(int(Path(f"/proc/{p.pid}/schedstat").read_text().split()[0]) for p in procs) / 1e9


def percentile(ordered, share):
    return ordered[math.ceil(share * len(ordered)) - 1]


async def trial(address, procs, source, clients, nodelay):
    peaks = [memory(procs)]
    stopped = threading.Event()

    def sample():
        while not stopped.wait(.01):
            peaks.append(memory(procs))

    sampler = asyncio.create_task(asyncio.to_thread(sample))
    before = cpu_seconds(procs)
    count = max(100, 3 * clients)
    try:
        seconds, latencies = await traffic(address, source, clients, count, nodelay)
        cpu = cpu_seconds(procs) - before
    finally:
        stopped.set()
        await sampler
    return dict(requests=count, mibps=count / seconds, cpuMsPerMiB=1000 * cpu / count,
                p50ms=statistics.median(latencies), p95ms=percentile(latencies, .95), rssMiB=max(peaks))


async def run(profile, chunk, nodelay, clients=CLIENTS, rounds=ROUNDS):
    request = http_request(fixture(profile)[0])
    with contextlib.ExitStack() as stack:
        source = stack.enter_context(os.fdopen(os.memfd_create("upload"), "w+b"))
        source.write(request)
        source.flush()
        pools = {name: stack.enter_context(pool(name, chunk)) for name in COMMANDS}
        for address, _ in pools.values():
            await traffic(address, source, 8, 24, nodelay)
        for index, level in enumerate(clients):
            for r in range(rounds):
                # Alternate which parser goes first.
                for engine in (reversed(pools) if (r + index) % 2 else pools):
                    result = await trial(*pools[engine], source, level, nodelay)
                    yield dict(profile=profile, files=FILE_COUNTS[profile], chunk=chunk, nodelay=nodelay,
                               clients=level, round=r + 1, engine=engine, python=platform.python_version(),
                               **{k: round(v, 3) for k, v in result.items()})


def report(trials):
    """One table row per setting. Ratios compare the two parsers within each round."""
    groups = {}
    for t in trials:
        key = t["profile"], t["files"], t["chunk"], t["nodelay"], t["clients"]
        groups.setdefault(key, {}).setdefault(t["engine"], []).append(t)
    lines = ["| Profile | Files | Read KiB | No-delay | Clients | Python MiB/s | Blood MiB/s | Blood / Python (range) | Python p95 ms | Blood p95 ms |",
             "|---|---:|---:|---|---:|---:|---:|---:|---:|---:|"]
    for (profile, files, chunk, nodelay, clients), engines in groups.items():
        pairs = [sorted(engines[name], key=lambda t: t["round"]) for name in ("python", "blood")]
        ratios = [b["mibps"] / p["mibps"] for p, b in zip(*pairs, strict=True)]
        speed, wait = ([statistics.median(t[field] for t in side) for side in pairs]
                       for field in ("mibps", "p95ms"))
        lines.append(f"| {profile} | {files} | {chunk // 1024} | {'on' if nodelay else 'off'} | {clients} "
                     f"| {speed[0]:.0f} | {speed[1]:.0f} "
                     f"| **{statistics.median(ratios):.1f}x** ({min(ratios):.1f}–{max(ratios):.1f}) "
                     f"| {wait[0]:.1f} | {wait[1]:.1f} |")
    return "\n".join(lines)


async def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("profiles", nargs="*", choices=[*FILE_COUNTS, []], help="default: all")
    parser.add_argument("--chunk", type=int, choices=[4096, 65536], default=65536, help="largest read, in bytes")
    parser.add_argument("--nagle", action="store_true", help="leave the client's no-delay setting off")
    parser.add_argument("--smoke", action="store_true", help="one short round, to check that everything runs")
    parser.add_argument("--report", action="store_true", help="read saved lines from stdin and print a table")
    args = parser.parse_args()
    if args.report:
        print(report([json.loads(line) for line in sys.stdin]))
        return
    quick = dict(clients=(1, 8), rounds=1) if args.smoke else {}
    for profile in args.profiles or FILE_COUNTS:
        async for row in run(profile, args.chunk, not args.nagle, **quick):
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
