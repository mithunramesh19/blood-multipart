"""Local FormData demo. Publish port 3000 on loopback only.

The request is spooled once. After independently hashing the bytes between
the browser's single file headers and closing boundary, verify both outputs.
Only then time three alternating pairs of fresh CLI processes. Median wall
time includes startup and GNU time. Peak RSS is the largest parser process
sample, excluding the server, network, spool and verification passes.
"""

import asyncio
import copy
import hashlib
import json
import re
import statistics
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from python_multipart.multipart import parse_options_header

import bench
import loadtest

MAX_FILE = 128 * 1024 * 1024
MAX_BODY = MAX_FILE + 8192


def payload(body, length, boundary):
    """Check just the browser framing we promise, independently of parser output."""
    body.seek(0)
    header, sep, _ = body.read(8192).partition(b"\r\n\r\n")
    opening, *lines = header.split(b"\r\n")
    if not sep or opening != b"--" + boundary:
        raise ValueError("Missing opening boundary or file headers.")
    headers = {}
    for line in lines:
        key, colon, value = line.partition(b":")
        if not colon or key.lower() in headers:
            raise ValueError("Invalid file headers.")
        headers[key.lower()] = value.strip()
    kind, options = parse_options_header(headers.get(b"content-disposition"))
    if kind != b"form-data" or b"filename" not in options:
        raise ValueError("Choose a file to upload.")

    # Browsers differ on whether the closing delimiter has a final CRLF.
    start = len(header) + len(sep)
    close = b"\r\n--" + boundary + b"--"
    body.seek(max(0, length - len(close) - 2))
    tail = body.read()
    if tail.endswith(b"\r\n"):
        length -= 2
        tail = tail[:-2]
    size = length - len(close) - start
    if size < 0 or not tail.endswith(close):
        raise ValueError("Missing closing boundary.")
    if size > MAX_FILE:
        raise OverflowError

    # For multiple parts the internal framing is included here, so the raw
    # parser output cannot match. No timings are reported for such requests.
    digest = hashlib.sha256()
    body.seek(start)
    remaining = size
    while remaining:
        chunk = body.read(min(bench.CHUNK, remaining))
        if not chunk:
            raise ValueError("Incomplete file.")
        digest.update(chunk)
        remaining -= len(chunk)
    return size, digest.hexdigest()


def compare(body, length, boundary):
    size, sha = payload(body, length, boundary)
    commands = bench.commands(boundary.decode("ascii"))
    try:
        bench.verify(body, sha, commands)
    except ValueError as error:
        raise VerificationError from error
    result = {"bytes": size, "sha256": sha}
    with tempfile.TemporaryDirectory() as directory:
        samples = bench.measure(body, Path(directory) / "rss", commands, 3)
    for name, values in samples.items():
        wall, rss = zip(*values)
        result[name.lower()] = {"ms": statistics.median(wall), "rssKiB": max(rss)}
    return result


class VerificationError(Exception):
    """The parsers did not extract exactly the framed file."""


# Each publication swaps a complete snapshot. HTTP readers never traverse a
# mutable trial list while the load thread appends the next latency sample.
def recorded():
    path = Path("results/binary-65536.json")
    if path.exists():
        return {**json.loads(path.read_text()), "recorded": True}
    return {**loadtest.initial("binary", 65536), "running": False, "active": "Ready"}


snapshot = recorded()


def matrix_data():
    def read(folder, profiles=("binary", "fields", "batch")):
        rows = []
        for profile in profiles:
            for chunk in (65536, 4096):
                path = folder / f"{profile}-{chunk}.json"
                if path.exists():
                    run = json.loads(path.read_text())
                    rows.append(dict(profile=profile, chunk=chunk, rows=run["rows"]))
        return rows

    return dict(samples=read(Path("results")), repeats=read(Path("results/repeat")),
                controlled=read(Path("results/controlled"), (*loadtest.FILE_COUNTS, "near")))


matrix = matrix_data()


def publish(state):
    global snapshot
    snapshot = copy.deepcopy(state)


def background(profile, chunk, lock, nodelay):
    try:
        asyncio.run(loadtest.run(profile, chunk, publish, nodelay=nodelay))
    except Exception as exc:
        import traceback
        traceback.print_exc()
        publish({**snapshot, "running": False, "active": "Stopped", "error": str(exc)})
    finally:
        lock.release()


class Handler(BaseHTTPRequestHandler):
    timeout = 30
    measuring = threading.Lock()

    def reply(self, status, data, content_type="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/load/tcp.json", "/load/tcp-repeat.json"):
            return self.reply(200, (Path("results") / self.path.split("/")[-1]).read_bytes())
        controlled = re.fullmatch(r"/load/controlled/([a-z]+)-(65536|4096)\.json", self.path)
        if controlled and controlled[1] in (*loadtest.FILE_COUNTS, "near"):
            path = Path("results/controlled") / f"{controlled[1]}-{controlled[2]}.json"
            if path.is_file():
                return self.reply(200, path.read_bytes())
        sample = re.fullmatch(r"/load/recorded/((?:binary|fields|batch)-(?:65536|4096)\.json)", self.path)
        if sample:
            path = Path("results") / sample[1]
            if path.is_file():
                return self.reply(200, path.read_bytes())
            return self.reply(404, {"error": "Sample unavailable."})
        if self.path == "/load/matrix":
            return self.reply(200, matrix)
        if self.path == "/load":
            return self.reply(200, Path("load.html").read_bytes(), "text/html; charset=utf-8")
        if self.path == "/load/state":
            return self.reply(200, {k: v for k, v in snapshot.items() if k != "trials"})
        if self.path == "/load/data":
            return self.reply(200, snapshot)
        if self.path != "/":
            return self.reply(404, {"error": "Unknown path."})
        self.reply(200, Path("index.html").read_bytes(), "text/html; charset=utf-8")

    def do_POST(self):
        if self.path not in ("/upload", "/load/run"):
            return self.reply(404, {"error": "Unknown path."})
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.reply(403, {"error": "Open the demo directly."})
        if self.path == "/load/run":
            return self.start_load()
        # Browsers may open idle connections. Handle those independently,
        # but never let two benchmarks compete or spool files concurrently.
        if not self.measuring.acquire(blocking=False):
            return self.reply(409, {"error": "A comparison is already running."})
        try:
            status, result = self.upload()
        finally:
            self.measuring.release()
        # A client can send the next request as soon as it receives this reply.
        self.reply(status, result)

    def start_load(self):
        # Only allow fixed, local workloads. Never accept target URLs.
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 256 or self.headers.get_content_type() != "application/json":
                raise ValueError
            options = json.loads(self.rfile.read(length))
            profile, chunk = options["profile"], options["chunk"]
            nodelay = options.get("nodelay", False)
            if type(nodelay) is not bool:
                raise ValueError
            if profile not in loadtest.PROFILES or type(chunk) is not int or chunk not in (4096, 65536):
                raise ValueError
        except (TypeError, ValueError, KeyError):
            return self.reply(400, {"error": "Choose a workload and a supported read size."})
        if not self.measuring.acquire(blocking=False):
            return self.reply(409, {"error": "A comparison is already running."})
        publish({**loadtest.initial(profile, chunk), "nodelay": nodelay})
        threading.Thread(target=background, args=(profile, chunk, self.measuring, nodelay), daemon=True).start()
        self.reply(202, {"running": True})

    def upload(self):
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or self.headers.get("Transfer-Encoding"):
            return 411, {"error": "Expected a fixed upload length."}
        if not re.fullmatch(r"[0-9]{1,18}", lengths[0]):
            return 400, {"error": "Invalid upload length."}
        length = int(lengths[0])
        boundary = self.headers.get_boundary() or ""
        if self.headers.get_content_type() != "multipart/form-data" or not re.fullmatch(
            r"[a-zA-Z0-9'()+_,./:=?-]{1,70}", boundary
        ):
            return 400, {"error": "Expected browser FormData with a boundary."}
        try:
            if length > MAX_BODY:
                raise OverflowError
            with tempfile.TemporaryFile() as body:
                remaining = length
                while remaining:
                    data = self.rfile.read(min(remaining, bench.CHUNK))
                    if not data:
                        raise ValueError("Incomplete upload.")
                    body.write(data)
                    remaining -= len(data)
                result = compare(body, length, boundary.encode("ascii"))
        except OverflowError:
            return 413, {"error": "Choose a file up to 128 MiB."}
        except ValueError as error:
            return 400, {"error": str(error)}
        except (VerificationError, subprocess.CalledProcessError):
            return 422, {"error": "Could not verify exactly one file with both parsers."}
        except OSError:
            return 500, {"error": "The local benchmark could not run."}
        return 200, result


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 3000), Handler).serve_forever()
