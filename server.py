"""Local FormData demo. Publish port 3000 on loopback only.

The request is spooled once. After independently hashing the bytes between
the browser's single file headers and closing boundary, verify both outputs.
Only then time three alternating pairs of fresh CLI processes. Median wall
time includes startup and GNU time. Peak RSS is the largest parser process
sample, excluding the server, network, spool and verification passes.
"""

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
        if self.path != "/":
            return self.reply(404, {"error": "Unknown path."})
        self.reply(200, Path("index.html").read_bytes(), "text/html; charset=utf-8")

    def do_POST(self):
        if self.path != "/upload":
            return self.reply(404, {"error": "Unknown path."})
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.reply(403, {"error": "Open the demo directly."})
        # Browsers may open idle connections. Handle those independently,
        # but never let two benchmarks compete or spool files concurrently.
        if not self.measuring.acquire(blocking=False):
            return self.reply(409, {"error": "A comparison is already running."})
        try:
            self.upload()
        finally:
            self.measuring.release()

    def upload(self):
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or self.headers.get("Transfer-Encoding"):
            return self.reply(411, {"error": "Expected a fixed upload length."})
        if not re.fullmatch(r"[0-9]{1,18}", lengths[0]):
            return self.reply(400, {"error": "Invalid upload length."})
        length = int(lengths[0])
        boundary = self.headers.get_boundary() or ""
        if self.headers.get_content_type() != "multipart/form-data" or not re.fullmatch(
            r"[a-zA-Z0-9'()+_,./:=?-]{1,70}", boundary
        ):
            return self.reply(400, {"error": "Expected browser FormData with a boundary."})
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
            return self.reply(413, {"error": "Choose a file up to 128 MiB."})
        except ValueError as error:
            return self.reply(400, {"error": str(error)})
        except (VerificationError, subprocess.CalledProcessError):
            return self.reply(422, {"error": "Could not verify exactly one file with both parsers."})
        except OSError:
            return self.reply(500, {"error": "The local benchmark could not run."})
        self.reply(200, result)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 3000), Handler).serve_forever()
