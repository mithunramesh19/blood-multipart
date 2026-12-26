"""Issue #27 regressions. Check payloads independently of callback segmentation."""
import unittest

import python_multipart
from python_multipart.exceptions import MultipartParseError

from native import MultipartParser


def cases():
    head = b'--ABC\r\nContent-Disposition: form-data; name="file"; filename="a"\r\n\r\n'
    next_part = b'\r\n--ABC\r\nContent-Disposition: form-data; name="note"\r\n\r\nSECOND'
    close = b"\r\n--ABC--"
    overlap = b"DATA\r\n--A"
    yield "overlap", head + overlap + next_part + close, [overlap, b"SECOND"], True
    yield "overlap-close", head + overlap + close, [overlap], True
    for data in (b"DATA\r\n--AZ", b"DATA\r\r\r", b"DATA\r\n--ABC-X"):
        yield repr(data), head + data + next_part + close, [data, b"SECOND"], True
    yield "truncated", head + overlap + next_part + close[:-1], [overlap, b"SECOND"], False


def reads(body):
    yield [body]
    for i in range(1, len(body)):
        yield [body[:i], body[i:]]
    yield [body[i:i + 1] for i in range(len(body))]


def check_cases(test, factory):
    for name, body, expected, complete in cases():
        for chunks in reads(body):
            with test.subTest(name=name, reads=len(chunks), first=len(chunks[0])):
                parts, events = [], []

                def begin():
                    parts.append(bytearray())
                    events.append("begin")

                parser = factory(b"ABC", {
                    "on_part_begin": begin,
                    "on_part_data": lambda b, i, j: parts[-1].extend(b[i:j]),
                    "on_part_end": lambda: events.append("finish"),
                    "on_end": lambda: events.append("end"),
                })
                for chunk in chunks:
                    parser.write(chunk)
                if complete or factory is python_multipart.MultipartParser:
                    parser.finalize()
                else:
                    with test.assertRaises(MultipartParseError):
                        parser.finalize()
                test.assertEqual(parts, expected)
                trace = ["begin", "finish"] * len(expected)
                test.assertEqual(events, trace + ["end"] if complete else trace[:-1])


class BoundaryTests(unittest.TestCase):
    def test_python(self):
        check_cases(self, python_multipart.MultipartParser)

    def test_blood(self):
        check_cases(self, MultipartParser)


class TrialTests(unittest.TestCase):
    def test_missing_reordered_or_inconsistent_records_fail(self):
        import json
        from pathlib import Path
        from native.boundary.report import validate

        rows = list(map(json.loads, Path("native/boundary/run.jsonl").read_text().splitlines()))
        validate(rows)
        for broken in (rows[:-1], rows[::-1],
                       [dict(rows[0], peaks={}), *rows[1:]],
                       [dict(rows[0], median_mib_s=dict(rows[0]["median_mib_s"], state=1)), *rows[1:]]):
            with self.assertRaises(ValueError):
                validate(broken)
