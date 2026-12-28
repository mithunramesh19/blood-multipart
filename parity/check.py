"""Check whether Blood and Python see the same multipart upload.

Read this file starting at main(). For each sample, Python parses the whole
body once to establish the expected outcome. Then Python repeats the parse
at five read sizes. In binary mode we also run Blood at each matching size.

Build decision
    CI builds the reader separately (see .github/workflows/parity.yml).
    Passing an executable lets us test other builds without changing this
    script. --oracle-only skips Blood entirely.

AI assumptions to review
    The comparison treats python-multipart 0.0.37 as a useful baseline.
    Agreement can hide a shared bug. Requiring an explicit end event is a
    project policy, even when Python returns normally. No AI judges results.

TODO: Exercise varying read sizes within one upload. Today's CLI accepts
one maximum read size per process, so it cannot request a specific sequence.
"""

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
    """Collect real request bodies and small examples that isolate edge cases.

    @yield (case name, boundary without the leading --, raw body bytes).
    @raises ValueError if the upstream manifest has the wrong entry count.
    """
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

    # A part with headers and no body: the blank line's CRLF opens the next delimiter.
    head = b'--cut\r\nContent-Disposition: form-data; name="note"\r\n\r\n'
    yield "empty_part", "cut", head + start + b"x\r\n--cut--"
    yield "empty_last_part", "cut", head + b"--cut--"
    yield "empty_part_lookalike", "cut", head + b"--cutX\r\n--cut--"

    # Probe both sides of the header length and count limits.
    for length in (4224, 4225):
        yield f"line_{length}", "cut", b"--cut\r\nX:" + b"a" * (length-2) + b"\r\n\r\nx\r\n--cut--"
    for count in (8, 9):
        yield f"headers_{count}", "cut", b"--cut\r\n" + b"X: v\r\n" * count + b"\r\nx\r\n--cut--"
    for name, pad in [("long_padding", b" " * 5000), ("bad_padding", b" x")]:
        yield name, "cut", start + b"x\r\n--cut" + pad + b"\r\n\r\ny\r\n--cut--"


def reference(boundary, body, chunk):
    """Translate Python callbacks into the line format printed by Blood.

    @param boundary Multipart delimiter token, without the leading --.
    @param body Raw bytes, including the multipart framing.
    @param chunk Positive number of bytes per write, except the last may be shorter.
    @return (status, events). "accept" includes the normalized event list.
        "reject" means a parser exception and "unfinished" means no final F.
        Both discard partial output because the upload cannot be committed.
    """
    events = []
    key, value = bytearray(), bytearray()

    def header_end():
        """Emit one header after all fragments of its name and value arrive."""
        events.append(b"H " + key.hex().encode() + b" " + value.hex().encode())
        key.clear()
        value.clear()

    # P and E surround one part. F confirms the whole message, even if empty.
    # Hex keeps binary data (including newlines) on one line per event.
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
    """Make different read boundaries comparable without crossing parts.

    @param events Byte strings such as [b"P", b"D 61", b"D 6263", b"E", b"F"].
    @return A new list with adjacent data joined (here, b"D 616263" for abc).
        Empty data contributes no bytes. All other lines retain their order.
    @raises ValueError for malformed hex in a data line.
    """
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
    """Run one Blood process and report the first disagreement.

    @param binary Path to the compiled reader in trace mode.
    @param boundary Token passed as the first command-line argument.
    @param body Raw upload sent to stdin, without HTTP request headers.
    @param chunk Maximum bytes Blood should read at once (second argument).
    @param status Python outcome from reference().
    @param expected Normalized Python events for an accepted upload.
    @return None for agreement, otherwise a diagnostic for main() to print.
    @raises subprocess.TimeoutExpired if the reader exceeds five seconds.
    @raises ValueError if its data cannot be decoded.
    @raises OSError if the reader cannot be launched.
    """
    run = subprocess.run([binary, boundary, str(chunk)], input=body,
                         capture_output=True, timeout=5)
    # A crash or a completed message followed by exit 1 is not a rejection.
    # We allow different error offsets and partial events before rejection.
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
    """Run the sample matrix and print failures by case and read size.

    @return 0 if every comparison passes, 1 if any comparison fails.
    @raises SystemExit with code 2 for CLI errors or the wrong Python parser version.
    """
    args = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    mode = args.add_mutually_exclusive_group(required=True)
    mode.add_argument("binary", type=Path, nargs="?",
                      help="path to a compiled Blood reader to compare with Python")
    mode.add_argument("--oracle-only", action="store_true",
                      help="check Python across read sizes without running Blood")
    opts = args.parse_args()
    if python_multipart.__version__ != "0.0.37":
        args.error("Install the pinned reference from parity/requirements.txt")
    logging.getLogger("python_multipart.multipart").setLevel(logging.ERROR)
    failed = total = 0
    for name, boundary, body in cases():
        # A single write is the baseline. Empty input still needs a positive step.
        status, expected = reference(boundary, body, max(1, len(body)))
        if status == "unfinished":
            print(f"{name}: no upstream on_end, requiring strict rejection")
        for chunk in CHUNKS:
            total += 1
            error = None
            # If Python disagrees with itself, we cannot blame Blood for this case.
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
