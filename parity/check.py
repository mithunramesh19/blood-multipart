"""Compare raw multipart callbacks with python-multipart across read sizes."""

import argparse
import json
import logging
import subprocess
from pathlib import Path

import python_multipart
from python_multipart.exceptions import FormParserError

FIXTURES = Path(__file__).with_name("fixtures")
CHUNKS = (1, 2, 7, 31, 65536)


def cases():
    boundaries = json.loads((FIXTURES / "boundaries.json").read_text())
    if len(boundaries) != 35:
        raise ValueError("Expected all 35 upstream cases")
    for name, boundary in boundaries.items():
        yield name, boundary, (FIXTURES / f"{name}.http").read_bytes()

    # Both full and partial boundary lookalikes must survive as binary payload.
    payload = bytes(range(256)) + b"\r\n--cut-X\r\n--cu\x00\xff\r\n--cut\rX"
    start = b'--cut\r\nContent-Disposition: form-data; name="f"; filename="blob"\r\n\r\n'
    yield "binary", "cut", start + payload + b"\r\n--cut--\r\n"
    yield "truncated", "cut", start + payload + b"\r\n--cut-"
    yield "missing_headers_end", "cut", start[:-2]
    yield "empty_input", "cut", b""
    yield "bare_lf", "cut", b"--cut\r\nX: a\nb\r\n\r\nx\r\n--cut--"
    yield "duplicate_headers", "cut", b"--cut\r\nX:  1\r\nX: 2\r\n\r\n\r\n--cut--"


    for length in (4224, 4225):
        yield f"line_{length}", "cut", b"--cut\r\nX:" + b"a" * (length-2) + b"\r\n\r\nx\r\n--cut--"
    for count in (8, 9):
        yield f"headers_{count}", "cut", b"--cut\r\n" + b"X: v\r\n" * count + b"\r\nx\r\n--cut--"
    for name, pad in [("long_padding", b" " * 5000), ("bad_padding", b" x")]:
        yield name, "cut", start + b"x\r\n--cut" + pad + b"\r\n\r\ny\r\n--cut--"


def reference(boundary, body, chunk):
    events = []
    key, value = bytearray(), bytearray()

    def header_end():
        events.append(b"H " + key.hex().encode() + b" " + value.hex().encode())
        key.clear()
        value.clear()

    callbacks = {
        "on_part_begin": lambda: events.append(b"P"),
        "on_header_field": lambda b, i, j: key.extend(b[i:j]),
        "on_header_value": lambda b, i, j: value.extend(b[i:j]),
        "on_header_end": header_end,
        "on_part_data": lambda b, i, j: events.append(b"D " + b[i:j].hex().encode()),
        "on_part_end": lambda: events.append(b"E"),
        "on_end": lambda: events.append(b"F"),
    }
    try:
        parser = python_multipart.MultipartParser(boundary, callbacks)
        for pos in range(0, len(body), chunk):
            parser.write(body[pos:pos + chunk])
        parser.finalize()
    except FormParserError:
        return "reject", []
    # In 0.0.37 finalize() can silently return before on_end. Require closure.
    if events[-1:] != [b"F"]:
        return "unfinished", []
    return "accept", normalize(events)


def normalize(events):
    """Ignore D callback segmentation, preserving every payload byte and part."""
    result = []
    for line in events:
        if line.startswith(b"D "):
            data = bytes.fromhex(line[2:].decode("ascii"))
            if data:
                if not result or not isinstance(result[-1], bytearray):
                    result.append(bytearray())
                result[-1].extend(data)
        else:
            result.append(line)
    # Keep data tagged so a payload byte 0x45 cannot pass as an E marker.
    return [b"D " + item.hex().encode() if isinstance(item, bytearray) else item
            for item in result]


def compare(binary, boundary, body, chunk, status, expected):
    run = subprocess.run([binary, boundary, str(chunk)], input=body,
                         capture_output=True, timeout=5)
    if status != "accept":
        if run.returncode != 1 or b"F" in run.stdout.splitlines():
            return f"expected rejection, got exit {run.returncode}, {run.stdout[-60:]!r}"
    elif run.returncode:
        return f"exit {run.returncode}, stderr {run.stderr[:100]!r}"
    else:
        actual = normalize(run.stdout.splitlines())
        if actual != expected:
            for i, (a, e) in enumerate(zip(actual, expected)):
                if a != e:
                    return f"event {i}: got {str(a)[:80]}, expected {str(e)[:80]}"
            return f"got {len(actual)} events, expected {len(expected)}"


def main():
    args = argparse.ArgumentParser(description=__doc__)
    mode = args.add_mutually_exclusive_group(required=True)
    mode.add_argument("binary", type=Path, nargs="?")
    mode.add_argument("--oracle-only", action="store_true")
    opts = args.parse_args()
    if python_multipart.__version__ != "0.0.37":
        args.error("Install the pinned reference from parity/requirements.txt")
    logging.getLogger("python_multipart.multipart").setLevel(logging.ERROR)
    failed = total = 0
    for name, boundary, body in cases():
        status, expected = reference(boundary, body, max(1, len(body)))
        if status == "unfinished":
            print(f"{name}: no upstream on_end, requiring strict rejection")
        for chunk in CHUNKS:
            total += 1
            error = None
            if reference(boundary, body, chunk) != (status, expected):
                error = "upstream disagrees with its single-write result"
            elif opts.binary:
                try:
                    error = compare(opts.binary.resolve(), boundary, body, chunk, status, expected)
                except (ValueError, subprocess.TimeoutExpired) as exc:
                    error = str(exc)
            if error:
                failed += 1
                print(f"FAIL {name} chunk={chunk}: {error}")
    label = "reference consistency only" if opts.oracle_only else "Blood vs python-multipart"
    print(f"{label}: {total - failed}/{total} checks passed")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
