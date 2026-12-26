"""Run on the Linux Docker host with python -m framework.run > results.jsonl."""
import asyncio
import json
import os
import platform
import subprocess
import time
from pathlib import Path

import aiohttp

from framework.protocol import CLIENTS, SIZES, fixture, metrics, verify

SERVERS = {"python": "http://127.0.0.1:8111", "blood": "http://127.0.0.1:8112"}


def worker(name):
    """Read the Uvicorn process on this host, outside the measured container."""
    container = subprocess.check_output(
        ["docker", "compose", "-f", "framework/compose.yaml", "ps", "-q", name], text=True
    ).strip()
    state = json.loads(subprocess.check_output(["docker", "inspect", container]))[0]
    pid = state["State"]["Pid"]
    if pid <= 0 or b"uvicorn" not in Path(f"/proc/{pid}/cmdline").read_bytes():
        raise RuntimeError("Expected a local Linux Docker host with Uvicorn as PID 1")
    return dict(pid=pid, image=state["Image"], started=state["State"]["StartedAt"])


def rss(pid):
    resident = Path(f"/proc/{pid}/statm").read_text().split()[1]
    return int(resident) * os.sysconf("SC_PAGE_SIZE") / 1024**2


async def batch(name, pid, payload, clients, count):
    mime, body, expected = payload
    samples = []
    times = []
    url = SERVERS[name]

    async def sample():
        while True:
            samples.append(rss(pid))
            await asyncio.sleep(0.005)

    async def client():
        for _ in range(count // clients):
            begin = time.perf_counter()
            async with session.post(url + "/upload", data=body, headers={"Content-Type": mime},
                                    allow_redirects=False) as response:
                raw = await response.read()
                elapsed = time.perf_counter() - begin
                if response.status != 200:
                    raise ValueError(f"HTTP {response.status}: {raw[:200]!r}")
                verify(json.loads(raw), expected, name)
                times.append(round(elapsed * 1000, 4))

    # Each batch starts with a fresh pool. Reuse connections within the batch.
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as session:
        monitor = asyncio.create_task(sample())
        start = time.perf_counter()
        try:
            async with asyncio.TaskGroup() as group:
                for _ in range(clients):
                    group.create_task(client())
            seconds = time.perf_counter() - start
        finally:
            monitor.cancel()
            try:
                await monitor
            except asyncio.CancelledError:
                pass
    if len(times) != count:
        raise ValueError("Incomplete batch")
    samples.append(rss(pid))
    return dict(parser=name, clients=clients, size=expected["size"], seconds=seconds,
                rss_mib=max(samples), samples=len(samples), latency_ms=times,
                **metrics(expected["size"], seconds, times))


async def main():
    workers = {name: worker(name) for name in SERVERS}
    if len({w["image"] for w in workers.values()}) != 1:
        raise RuntimeError("Workers must use the same image")
    print(json.dumps(dict(workers=workers, client=platform.python_version(), aiohttp=aiohttp.__version__,
                          kernel=platform.release(), cpus=len(os.sched_getaffinity(0)))), flush=True)
    for size in SIZES:
        payload = fixture(size)
        for name in SERVERS:
            await batch(name, workers[name]["pid"], payload, 1, 5)
        for clients in CLIENTS:
            for index in range(4):
                order = reversed(SERVERS) if index % 2 else SERVERS
                for position, name in enumerate(order):
                    row = await batch(name, workers[name]["pid"], payload, clients, 100)
                    print(json.dumps(dict(round=index+1, position=position+1, **row)), flush=True)
    if workers != {name: worker(name) for name in SERVERS}:
        raise RuntimeError("Worker changed during run")
    print(json.dumps({"complete": True}))


if __name__ == "__main__":
    asyncio.run(main())
