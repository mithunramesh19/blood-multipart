"""Local HTTP load experiment. All addresses are private loopback listeners."""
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
import tempfile
import threading
import time
from pathlib import Path

import bench

CLIENTS = (1, 10, 50, 100)
WORKERS = 4
ROUNDS = 3
MIB = 1 << 20


def fixture(profile, chunk=65536):
    """Verify original bytes outside timing. Timed requests only count payload."""
    with tempfile.TemporaryFile() as body:
        if profile == "binary":
            digest = bench.fixture(body, 1)
        elif profile in ("fields", "batch"):
            block = b"x" * 1024
            for i in range(1024):
                if profile == "batch":
                    header = (f'Content-Disposition: form-data; name="files"; filename="part-{i}.txt"\r\n'
                              'Content-Type: text/plain; charset=utf-8')
                else:
                    header = f'Content-Disposition: form-data; name="f{i}"'
                body.write(f'--upload-demo\r\n{header}\r\n\r\n'.encode())
                body.write(block + b"\r\n")
            body.write(b"--upload-demo--\r\n")
            digest = hashlib.sha256(block * 1024).hexdigest()
        else:
            raise ValueError("Unknown workload")
        commands = bench.commands(bench.BOUNDARY)
        commands["Python"][-1] = commands["Blood"][-2] = str(chunk)
        bench.verify(body, digest, commands)
        body.seek(0)
        data = body.read()
    return (b"POST /upload HTTP/1.1\r\nHost: localhost\r\n"
            b"Content-Type: multipart/form-data; boundary=upload-demo\r\n"
            + f"Content-Length: {len(data)}\r\nConnection: close\r\n\r\n".encode() + data)


def check_response(response):
    headers, _, payload = response.partition(b"\r\n\r\n")
    if not headers.startswith(b"HTTP/1.1 200 ") or payload != str(MIB).encode():
        raise ValueError(f"Worker returned unexpected result: {response[:120]!r}")


@contextlib.contextmanager
def pool(engine, chunk):
    """A single accept queue per engine. Never expose benchmark workers to the LAN."""
    cmd = (["./blood-multipart", "worker", str(chunk), "http"] if engine == "blood"
           else [sys.executable, "pyworker.py", str(chunk)])
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(256)
        workers = []
        try:
            for _ in range(WORKERS):
                workers.append(subprocess.Popen(cmd, stdin=listener, stdout=subprocess.PIPE))
            for proc in workers:
                if not select.select([proc.stdout], [], [], 10)[0] or proc.stdout.readline() != b"READY\n":
                    raise RuntimeError(f"{engine} worker failed to start")
            yield listener.getsockname(), workers
        finally:
            for proc in workers:
                proc.terminate()
            for proc in workers:
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                proc.stdout.close()


async def traffic(address, request, clients, count):
    """Closed loop: each client replaces a completed upload until the batch drains."""
    loop = asyncio.get_running_loop()
    latencies = []
    jobs = iter(range(count))

    async def client():
        for _ in jobs:
            start = time.perf_counter()
            with socket.socket() as sock:
                sock.setblocking(False)
                await loop.sock_connect(sock, address)
                # Reuse immutable pages across connections. Explicit offsets
                # prevent concurrent clients from sharing the file position.
                if isinstance(request, bytes):
                    await loop.sock_sendall(sock, request)
                else:
                    await loop.sock_sendfile(sock, request, offset=0, fallback=False)
                response = bytearray()
                while data := await loop.sock_recv(sock, 1024):
                    response.extend(data)
                    if len(response) > 4096:
                        raise ValueError("Oversized reply")
                check_response(response)
            latencies.append((time.perf_counter() - start) * 1000)

    start = time.perf_counter()
    async with asyncio.timeout(90), asyncio.TaskGroup() as group:
        for _ in range(clients):
            group.create_task(client())
    return time.perf_counter() - start, latencies


def memory(workers):
    # Sum resident pages across the four processes. Shared libraries count
    # once per worker. Kernel socket buffers and driver memory are excluded.
    total = 0
    for proc in workers:
        for line in Path(f"/proc/{proc.pid}/smaps_rollup").read_text().splitlines():
            if line.startswith("Rss:"):
                total += int(line.split()[1])
                break
        else:
            raise RuntimeError("Missing worker RSS")
    return total / 1024


async def trial(engine, pair, request, clients):
    address, workers = pair
    samples = [memory(workers)]
    stopped = threading.Event()

    def sample():
        while not stopped.wait(.01):
            samples.append(memory(workers))

    sampler = asyncio.create_task(asyncio.to_thread(sample))
    cpu = time.process_time()
    try:
        elapsed, latencies = await traffic(address, request, clients, max(100, 3 * clients))
        cpu = time.process_time() - cpu
    finally:
        stopped.set()
        await sampler
    samples.append(memory(workers))
    return dict(engine=engine, clients=clients, seconds=elapsed, latencyMs=latencies,
                rssMiB=max(samples), rssSamples=len(samples), driverCpuSeconds=cpu)


def summary(trials):
    times = sorted(ms for t in trials for ms in t["latencyMs"])
    return dict(engine=trials[0]["engine"], clients=trials[0]["clients"],
                rounds=len(trials), requests=len(times),
                mibps=len(times) / sum(t["seconds"] for t in trials),
                p50ms=statistics.median(times), p95ms=times[math.ceil(.95 * len(times)) - 1],
                rssMiB=max(t["rssMiB"] for t in trials))


def initial(profile, chunk):
    return dict(profile=profile, chunk=chunk, workers=WORKERS, rounds=ROUNDS,
                running=True, recorded=False, progress=0, active="Checking payloads",
                error=None, rows=[], trials=[], python=platform.python_version(),
                blood="0.0.23", multipart="0.0.37", platform=platform.platform())


async def run(profile, chunk, publish=lambda state: None, sender="sendfile"):
    state = initial(profile, chunk)
    publish(state)
    request = fixture(profile, chunk)
    state["requestSha256"] = hashlib.sha256(request).hexdigest()
    state["requestBytes"] = len(request)
    with contextlib.ExitStack() as stack:
        state["sender"] = sender
        if sender == "sendfile":
            source = stack.enter_context(os.fdopen(os.memfd_create("upload"), "w+b"))
            source.write(request)
            source.flush()
            request = source
        pools = {name: stack.enter_context(pool(name, chunk)) for name in ("blood", "python")}
        state["pids"] = {k: [p.pid for p in v[1]] for k, v in pools.items()}
        for address, _ in pools.values():
            await traffic(address, request, 8, 24)
        for index, clients in enumerate(CLIENTS):
            for r in range(ROUNDS):
                order = list(pools)
                if (r + index) % 2:
                    order.reverse()
                for name in order:
                    state["active"] = f"{name.title()} / {clients} clients / round {r+1} of {ROUNDS}"
                    publish(state)
                    result = await trial(name, pools[name], request, clients)
                    state["trials"].append(result)
                    state["progress"] = len(state["trials"]) / (2 * ROUNDS * len(CLIENTS))
                    state["rows"] = [summary(group) for n in CLIENTS for engine in pools
                                     if (group := [t for t in state["trials"]
                                                   if t["clients"] == n and t["engine"] == engine])]
                    publish(state)
    state.update(active="Complete", running=False)
    publish(state)
    return state


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["binary", "fields", "batch"])
    parser.add_argument("--chunk", type=int, choices=[4096, 65536], default=65536)
    parser.add_argument("--sender", choices=["copy", "sendfile"], default="sendfile")
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run(args.profile, args.chunk, sender=args.sender))))
