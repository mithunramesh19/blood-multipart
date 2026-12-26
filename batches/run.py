"""Run from the repo root with the PR 13 Compose services already up."""
import asyncio
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
from random import Random
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from framework.protocol import metrics, verify

TOTAL = 2 * 1024**2


def fixture(files, threshold):
    """Same byte stream for every shape, with distinct ordered file digests."""
    data = Random(41).randbytes(TOTAL)
    size = TOTAL // files
    body = [b'--bench-v1\r\nContent-Disposition: form-data; name="caption"\r\n\r\nQ4\r\n']
    expected = []
    for i in range(files):
        part = data[i * size:(i + 1) * size]
        name = f"{i}.bin"
        body.extend([f'--bench-v1\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
                     'Content-Type: application/octet-stream\r\n\r\n'.encode(), part, b'\r\n'])
        expected.append(dict(filename=name, size=size, sha256=sha256(part).hexdigest(),
                             rolled=size > threshold * 1024**2))
    body.append(b'--bench-v1--\r\n')
    return "multipart/form-data; boundary=bench-v1", b"".join(body), dict(caption="Q4", files=expected)


async def measure(server, port, parser, threshold, files, clients):
    import httpx  # Use the pinned client in the container.

    def rss():
        pages = Path(f"/proc/{server.pid}/statm").read_text().split()[1]
        return int(pages) * os.sysconf("SC_PAGE_SIZE") / 1024**2

    mime, body, expected = fixture(files, threshold)
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=60, trust_env=False) as client:
        async def upload():
            start = perf_counter()
            response = await client.post("/batch", content=body, headers={"Content-Type": mime})
            elapsed = perf_counter() - start
            response.raise_for_status()
            verify(response.json(), expected, parser)
            return elapsed * 1000

        # The inherited socket is bound before spawn. Wait for Uvicorn to listen.
        async with asyncio.timeout(30):
            while server.poll() is None:
                try:
                    health = await client.get("/health")
                    break
                except httpx.ConnectError:
                    await asyncio.sleep(.05)
            else:
                raise RuntimeError("Worker exited during startup")
        if health.json() != {"parser": parser, "pid": server.pid}:
            raise RuntimeError("Unexpected worker")
        await upload()  # One verified warmup before measuring resident growth.
        samples = [rss()]
        requests = 10 if clients == 1 else clients

        async def send():
            return [await upload() for _ in range(requests // clients)]

        start = perf_counter()
        tasks = asyncio.gather(*(send() for _ in range(clients)))
        while not tasks.done():
            await asyncio.wait([tasks], timeout=.005)
            samples.append(rss())
        times = [round(t, 4) for group in await tasks for t in group]
        seconds = perf_counter() - start
        return dict(pid=server.pid, parser=parser, threshold_mib=threshold, files=files,
                    requests=requests, clients=clients, seconds=seconds, latency_ms=times,
                    rolled=sum(f["rolled"] for f in expected["files"]), samples=len(samples),
                    idle_mib=samples[0], peak_mib=max(samples), growth_mib=max(samples)-samples[0],
                    **metrics(TOTAL, seconds, times))


def cell(folder, threshold, files, clients, parser):
    # Bind before spawn to avoid picking a busy port. Only the client and this
    # short-lived Uvicorn process use this port inside the container.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        fd = listener.fileno()
        with subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app:app", "--app-dir", folder, "--fd", str(fd),
             "--log-level", "warning", "--no-access-log"],
            pass_fds=(fd,), env=dict(os.environ, PARSER=parser, SPOOL_MIB=str(threshold))
        ) as server:
            try:
                return asyncio.run(measure(server, listener.getsockname()[1], parser, threshold, files, clients))
            finally:
                server.terminate()


def run(folder):
    cells = list(product((1, 4), (1, 2, 8), (1, 100), ("python", "blood")))
    for visit, order in enumerate((cells, reversed(cells)), 1):
        for case in order:
            print(json.dumps(dict(visit=visit, **cell(folder, *case))), flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--inside"]:
        with TemporaryDirectory() as folder:
            Path(folder, "app.py").write_text(sys.stdin.read())
            run(folder)
    else:
        # Both parser configurations run in the same Docker image. Keep the
        # live service untouched. Only the temporary module is sent over stdin.
        container = subprocess.check_output(
            ["docker", "compose", "-f", "framework/compose.yaml", "ps", "-q", "python"], text=True
        ).strip()
        image = subprocess.check_output(["docker", "inspect", "-f", "{{.Image}}", container], text=True).strip()
        print(json.dumps(dict(image=image, total_bytes=TOTAL)), flush=True)
        subprocess.run(["docker", "exec", "-i", container, "python", "-c", Path(__file__).read_text(), "--inside"],
                       input=Path(__file__).with_name("app.py").read_text(), text=True, check=True)
        print(json.dumps({"complete": True}))
