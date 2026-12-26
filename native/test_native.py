"""Exercise the actual shared library, including rejection and cleanup paths."""

import gc
import unittest
from unittest.mock import patch

from python_multipart.exceptions import MultipartParseError

from native import MultipartParser, _lib
from parity import check


class NativeTests(unittest.TestCase):
    def test_parity(self):
        # Reuse the existing callback collector unchanged. Patch only its factory.
        for name, boundary, body in check.cases():
            status, events = check.reference(boundary, body, max(1, len(body)))
            for size in check.CHUNKS:
                with self.subTest(name=name, chunk=size):
                    with patch.object(check.python_multipart, "MultipartParser", MultipartParser):
                        actual = check.reference(boundary, body, size)
                    expected = "accept" if status == "accept" else "reject"
                    self.assertEqual(actual, (expected, events))

    def test_many_parts_cross_batch_limit_and_incomplete_tail(self):
        trace = []
        parser = MultipartParser(b"b", {
            "on_part_begin": lambda: trace.append(bytearray()),
            "on_part_data": lambda buf, a, b: trace[-1].extend(buf[a:b]),
            "on_end": lambda: trace.append(None),
        })
        parts = [str(i).encode() for i in range(100)]
        body = b"".join(b"--b\r\nX: y\r\n\r\n" + part + b"\r\n" for part in parts)
        with patch.object(_lib, "mp_batch", wraps=_lib.mp_batch) as calls:
            parser.write(body + b"--b-")
            self.assertLess(calls.call_count, len(parts))
        parser.write(b"-")
        parser.finalize()
        self.assertEqual(trace, parts + [None])

    def test_callback_failure_before_later_invalid_event(self):
        def abort():
            raise LookupError("stop")
        parser = MultipartParser(b"b", {"on_part_begin": abort})
        with self.assertRaisesRegex(LookupError, "stop"):
            parser.write(b"--b\r\ninvalid header\r\n")
        self.assertEqual(_lib.mp_close(parser._id), 0)

    def test_interleaved(self):
        trace = []
        first = MultipartParser(b"a", {"on_headers_finished": lambda: trace.append("headers")})
        second = MultipartParser(b"b", {})
        self.assertEqual(first.write(b"--a\r\n\r\nx"), 8)
        second.write(b"--b--")
        second.finalize()
        first.write(b"\r\n--a--")
        first.finalize()
        self.assertEqual(trace, ["headers"])

    def test_invalid_boundary(self):
        for boundary in (b"", b"a\r", b"x" * 257):
            with self.assertRaises(MultipartParseError):
                MultipartParser(boundary, {})

    def test_cancellation(self):
        parser = MultipartParser(b"b", {})
        parser.write(b"--b\r")
        parser.close()
        parser.close()
        with self.assertRaises(ValueError):
            parser.write(b"more")

    def test_callback_failure(self):
        def abort():
            raise LookupError("stop")
        parser = MultipartParser(b"b", {"on_part_begin": abort})
        with self.assertRaisesRegex(LookupError, "stop"):
            parser.write(b"--b\r\n")
        with self.assertRaises(ValueError):
            parser.finalize()

    def test_abandoned_parser_releases_handle(self):
        parser = MultipartParser(b"b", {})
        handle = parser._id
        parser.write(b"--b\r")
        del parser
        gc.collect()
        # A stale generation must no longer be able to free a new request.
        replacement = MultipartParser(b"b", {})
        self.assertEqual(_lib.mp_close(handle), 0)
        replacement.write(b"--b--")
        replacement.finalize()

    def test_reentrant_call_aborts(self):
        parser = MultipartParser(b"b", {"on_part_begin": lambda: parser.write(b"")})
        with self.assertRaises(ValueError):
            parser.write(b"--b\r\n")
        self.assertEqual(_lib.mp_close(parser._id), 0)

    def test_reject_bytes_subclasses_with_overridden_length(self):
        class Longer(bytes):
            def __len__(self):
                return super().__len__() + 1
        with self.assertRaises(TypeError):
            MultipartParser(Longer(b"b"), {})
