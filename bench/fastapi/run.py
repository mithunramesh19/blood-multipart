"""Compare parsers over real HTTP and print one JSON line per measurement.

    python bench/fastapi/run.py stream --rounds 10 > results.jsonl

Servers run one at a time in turns, pinned to one core. The client and storage
use the other cores. Every response is checked against the files that were sent.
"""
import argparse
import hashlib
import http.client
import json
import os
import platform
import random
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIB, MIB = 1024, 1024 * 1024
BOUNDARY = b"----WebKitFormBoundary7MA4YWxkTrZu0gW3"
SERVER_CORE, CLIENT_CORE, STORAGE_CORES = "0", "1", "2,3"


def multipart(files):
    """Build a body the way a browser does, plus the answer we expect back."""
    body, expected = bytearray(), []
    for name, data in files:
        assert BOUNDARY not in data
        body += (b"--" + BOUNDARY + b'\r\nContent-Disposition: form-data; name="files"; filename="'
                 + name.encode() + b'"\r\nContent-Type: application/octet-stream\r\n\r\n')
        body += data
        body += b"\r\n"
        expected.append([len(data), hashlib.sha256(data).hexdigest()])
    body += b"--" + BOUNDARY + b"--\r\n"
    return bytes(body), expected


def binary(size, seed=1):
    return random.Random(seed).randbytes(size)


def csv(size):
    """Windows line endings: every line looks like the start of a boundary."""
    rng, rows, total = random.Random(2), [], 0
    while total < size:
        row = b"%d,%s,%d.%02d\r\n" % (rng.randrange(10**6), rng.choice([b"paid", b"open", b"void"]),
                                      rng.randrange(1000), rng.randrange(100))
        rows.append(row)
        total += len(row)
    return b"".join(rows)[:size]


def folder(count):
    """File sizes spread like a source folder: median 4 KiB, a few much larger."""
    rng = random.Random(3)
    sizes = [min(int(rng.lognormvariate(8.3, 1.4)), 2 * MIB) for _ in range(count)]
    return [(f"file-{i}.txt", binary(size, i)) for i, size in enumerate(sizes)]


def bodies():
    return {
        "one 256 KiB": lambda: [("photo.jpg", binary(256 * KIB))],
        "one 2 MiB": lambda: [("photo.jpg", binary(2 * MIB))],
        "one 64 MiB": lambda: [("video.mp4", binary(64 * MIB))],
        "one 64 MiB csv": lambda: [("rows.csv", csv(64 * MIB))],
        "10 small files": lambda: folder(10),
        "100 small files": lambda: folder(100),
        "200 small files": lambda: folder(200),
        "900 small files": lambda: folder(900),
        "900 tiny files": lambda: [(f"icon-{i}.png", binary(KIB, i)) for i in range(900)],
    }


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def get(port, path):
    link = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    link.request("GET", path)
    data = json.loads(link.getresponse().read())
    link.close()
    return data


@contextmanager
def server(parser, http_stack="httptools", storage=None):
    port = free_port()
    env = dict(os.environ, PARSER=parser, PYTHONPATH=os.pathsep.join(
        [str(HERE.parents[1] / "python"), os.environ.get("PYTHONPATH", "")]))
    env.pop("STORAGE", None)
    if storage:
        env["STORAGE"] = storage
    loop = "uvloop" if http_stack == "httptools" else "asyncio"
    process = subprocess.Popen(
        ["taskset", "-c", SERVER_CORE, sys.executable, "-m", "uvicorn", "--app-dir", str(HERE), "app:app",
         "--port", str(port), "--http", http_stack, "--loop", loop, "--no-access-log",
         "--log-level", "warning"], env=env)
    try:
        for _ in range(200):
            if process.poll() is not None:
                raise RuntimeError("Server exited early")
            try:
                assert get(port, "/stats")["parser"] == parser
                break
            except OSError:
                time.sleep(0.05)
        yield port
    finally:
        process.terminate()
        process.wait(20)


def send(link, path, body, piece=None, rate=None):
    """POST a body and return (seconds, reply). Optionally send small paced pieces."""
    headers = {"Content-Type": "multipart/form-data; boundary=" + BOUNDARY.decode()}
    start = time.perf_counter()
    if piece is None:
        link.request("POST", path, body, headers)
    else:
        link.putrequest("POST", path)
        for name, value in headers.items():
            link.putheader(name, value)
        link.putheader("Content-Length", str(len(body)))
        link.endheaders()
        for at in range(0, len(body), piece):
            wait = start + at / rate - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
            link.send(body[at:at + piece])
    reply = link.getresponse()
    raw = reply.read()
    seconds = time.perf_counter() - start
    if reply.status != 200:
        raise RuntimeError(f"HTTP {reply.status}: {raw[:200]!r}")
    return seconds, json.loads(raw)


def visit(port, path, body, expected, requests, clients=1, **pace):
    """Time a batch of requests against one server and check every reply."""
    times, errors = [], []
    counter = iter(range(requests))
    lock = threading.Lock()

    def work():
        link = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
        try:
            while True:
                with lock:
                    index = next(counter, None)
                if index is None:
                    return
                target = path + (f"?key=run-{index}" if path.endswith("store") else "")
                seconds, reply = send(link, target, body, **pace)
                if expected is not None and reply != expected:
                    raise RuntimeError("Server reported different files from the ones sent")
                times.append(seconds)
        except Exception as error:
            errors.append(error)
        finally:
            link.close()

    before = get(port, "/stats?reset=true")
    start = time.perf_counter()
    threads = [threading.Thread(target=work) for _ in range(clients)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    wall = time.perf_counter() - start
    if errors:
        raise errors[0]
    after = get(port, "/stats")
    times.sort()
    return {
        "median_ms": times[len(times) // 2] * 1000,
        "batch_s": wall,
        "cpu_ms": (after["cpu"] - before["cpu"]) * 1000 / requests,
        "peak_mib": after["peak_kib"] / 1024,
    }


# name: (route, bodies with requests per visit, extra settings)
SUITES = {
    "stream": ("/stream/hash", {"one 256 KiB": 1000, "one 2 MiB": 200, "one 64 MiB": 6, "one 64 MiB csv": 6,
                                "10 small files": 1000, "100 small files": 200, "900 small files": 20, "900 tiny files": 40}, {}),
    "form": ("/form/hash", {"one 256 KiB": 1000, "one 2 MiB": 200, "one 64 MiB": 4,
                            "10 small files": 1000, "100 small files": 100, "900 small files": 12, "900 tiny files": 20}, {}),
    "h11": ("/stream/hash", {"one 64 MiB": 4, "900 small files": 8}, {"http_stack": "h11"}),
    "slow": ("/stream/hash", {"one 2 MiB": 32, "100 small files": 32}, {"clients": 16, "piece": 1448, "rate": 1 * MIB}),
    "busy": ("/stream/hash", {"one 2 MiB": 320, "200 small files": 320}, {"clients": 32}),
    "store": ("/stream/store", {"one 64 MiB": 5, "100 small files": 5}, {}),
    "store-form": ("/form/store", {"one 64 MiB": 5, "100 small files": 5}, {}),
}


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("suite", choices=SUITES)
    options.add_argument("--rounds", type=int, default=10)
    options.add_argument("--parsers", default="python,blood", help="repeat one, as in python,python, to see the noise")
    options.add_argument("--only", help="run a single body by name")
    options.add_argument("--storage", help="S3 endpoint, for the store suites")
    args = options.parse_args()
    os.sched_setaffinity(0, {int(CLIENT_CORE)})

    route, plan, extra = SUITES[args.suite]
    extra = dict(extra)
    http_stack = extra.pop("http_stack", "httptools")
    arms = [f"{name}#{i}" for i, name in enumerate(args.parsers.split(","))]
    print(json.dumps({"suite": args.suite, "route": route, "http": http_stack, "storage": args.storage, **extra,
                      "python": platform.python_version(), "kernel": platform.release()}), flush=True)
    for name, requests in plan.items():
        if args.only and name != args.only:
            continue
        body, expected = multipart(bodies()[name]())
        for turn in range(args.rounds):
            # Fresh processes each round, in alternating order.
            for arm in arms if turn % 2 == 0 else arms[::-1]:
                parser = arm.split("#")[0]
                if parser == "none" and route.endswith("store") and len(expected) > 1:
                    continue  # it cannot split files, so it would store one object, not many
                check = None if parser == "none" else expected
                with server(parser, http_stack, args.storage) as port:
                    visit(port, route, body, check, max(2, requests // 4), **extra)  # warm up
                    row = visit(port, route, body, check, requests, **extra)
                print(json.dumps({"suite": args.suite, "body": name, "bytes": len(body), "round": turn,
                                  "arm": arm, **row}), flush=True)


if __name__ == "__main__":
    main()
