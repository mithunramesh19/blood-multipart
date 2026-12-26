"""Compare fresh Linux CLI processes after checking both against the original payload."""

import hashlib
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BOUNDARY = "upload-demo"
CHUNK = 65536
ROUNDS = 5

# Run only the reference parser and its tiny adapter in the timed Python process.
# No benchmark imports, hashing, HTTP server, or disk upload handling in either CLI.
REFERENCE = """
import sys
import python_multipart as mp

if mp.__version__ != "0.0.37":
    sys.exit("Install python-multipart==0.0.37")

def emit(data, start, end):
    sys.stdout.buffer.write(memoryview(data)[start:end])

parser = mp.MultipartParser(sys.argv[1], {"on_part_data": emit})
size = int(sys.argv[2])
while chunk := sys.stdin.buffer.read(size):
    parser.write(chunk)
parser.finalize()
"""
def commands(boundary):
    """Use the exact same boundary and read budget for both processes."""
    return {
        "Python": [sys.executable, "-c", REFERENCE, boundary, str(CHUNK)],
        "Blood": ["./blood-multipart", boundary, str(CHUNK), "raw"],
    }


def fixture(body, mib):
    """Repeat a binary block with a near-boundary once per 64 KiB of file data."""
    body.write(f"--{BOUNDARY}\r\n".encode())
    body.write(b'Content-Disposition: form-data; name="file"; filename="demo.bin"\r\n')
    body.write(b"Content-Type: application/octet-stream\r\n\r\n")
    block = bytearray(range(256)) * (CHUNK // 256)
    near = f"\r\n--{BOUNDARY[:-1]}X".encode()
    block[:len(near)] = near
    expected = hashlib.sha256()
    for _ in range(mib * 1024 * 1024 // CHUNK):
        body.write(block)
        expected.update(block)
    body.write(f"\r\n--{BOUNDARY}--\r\n".encode())
    body.flush()
    return expected.hexdigest()


def verify(body, expected, commands):
    for name, command in commands.items():
        body.seek(0)
        with tempfile.TemporaryFile() as output:
            subprocess.run(command, stdin=body, stdout=output, check=True)
            output.seek(0)
            digest = hashlib.file_digest(output, "sha256").hexdigest()
            if digest != expected:
                raise ValueError(f"{name} returned {digest}, expected {expected}")


def measure(body, rss_path, commands, rounds):
    # GNU time launches each parser from a small process so its RSS measurement
    # excludes Python's benchmark driver. The wall clock includes both launches.
    samples = {name: [] for name in commands}
    for i in range(rounds):
        for name in (reversed(commands) if i % 2 else commands):
            body.seek(0)
            start = time.perf_counter_ns()
            subprocess.run(
                ["time", "-f", "%M", "-o", rss_path, *commands[name]],
                stdin=body, stdout=subprocess.DEVNULL, check=True,
            )
            elapsed_ms = (time.perf_counter_ns() - start) / 1e6
            samples[name].append((elapsed_ms, int(rss_path.read_text())))
    return samples


def report(samples):
    for name, values in samples.items():
        wall, rss = zip(*values)
        print(f"{name}: median {statistics.median(wall):.2f} ms "
              f"(range {min(wall):.2f}–{max(wall):.2f}), peak RSS {max(rss)} KiB")


def main():
    print(f"{ROUNDS} alternating pairs, fresh processes, {CHUNK} bytes/read, stdout to /dev/null")
    with tempfile.TemporaryDirectory() as tmp:
        for mib in (1, 64):
            with tempfile.TemporaryFile() as body:
                expected = fixture(body, mib)
                verify(body, expected, commands(BOUNDARY))
                print(f"{mib} MiB verified for both parsers, SHA-256 {expected}")
                report(measure(body, Path(tmp) / "rss", commands(BOUNDARY), ROUNDS))


if __name__ == "__main__":
    main()
