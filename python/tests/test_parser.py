"""The callback class, compared with python-multipart on the same uploads."""

import gc
from pathlib import Path
import random
import sys
import unittest
from unittest.mock import patch

import python_multipart
from python_multipart.exceptions import FormParserError

from blood_multipart import MultipartError, MultipartParser, _native

sys.path.insert(0, str(Path(__file__).parents[2] / "parity"))
import check  # noqa: E402


def trace(factory, boundary, chunks, **limits):
    """Parse the chunks into (accepted, events). Adjacent data is joined."""
    events = []

    def data(buffer, start, end):
        if start == end:
            return
        if events and events[-1][0] == "data":
            events[-1] = ("data", events[-1][1] + buffer[start:end])
        else:
            events.append(("data", buffer[start:end]))

    # Python may split a name or value across calls, so join those too.
    name, value = bytearray(), bytearray()

    def header():
        events.append(("header", bytes(name), bytes(value)))
        name.clear()
        value.clear()

    parser = factory(boundary, {
        "on_part_begin": lambda: events.append(("begin",)),
        "on_header_begin": lambda: events.append(("header begins",)),
        "on_header_field": lambda b, i, j: name.extend(b[i:j]),
        "on_header_value": lambda b, i, j: value.extend(b[i:j]),
        "on_header_end": header,
        "on_headers_finished": lambda: events.append(("headers done",)),
        "on_part_data": data,
        "on_part_end": lambda: events.append(("end",)),
        "on_end": lambda: events.append(("complete",)),
    }, **limits)
    try:
        for chunk in chunks:
            parser.write(chunk)
        parser.finalize()
    except FormParserError:
        return False, None
    # python-multipart returns normally from a cut-off upload. We never accept one.
    if events[-1:] != [("complete",)]:
        return False, None
    return True, events


def split(body, cuts):
    edges = [0, *sorted(cuts), len(body)]
    return [body[a:b] for a, b in zip(edges, edges[1:])]


class SameAsPython(unittest.TestCase):
    def test_every_sample_at_every_read_size(self):
        for name, boundary, body in check.cases():
            expected = trace(python_multipart.MultipartParser, boundary, [body])
            for size in check.CHUNKS:
                with self.subTest(name=name, size=size):
                    chunks = [body[i:i + size] for i in range(0, len(body), size)]
                    self.assertEqual(trace(MultipartParser, boundary, chunks), expected)

    def test_every_split_of_boundary_lookalikes(self):
        # The CR that ends a false boundary can also start the real one (issue #27).
        head = b'--ABC\r\nContent-Disposition: form-data; name="f"\r\n\r\n'
        for data in (b"DATA\r\n--A", b"DATA\r\n--AZ", b"DATA\r\r\r", b"DATA\r\n--ABC-X"):
            body = head + data + b"\r\n" + head + b"SECOND\r\n--ABC--"
            for cut in range(len(body)):
                accepted, events = trace(MultipartParser, b"ABC", split(body, [cut]))
                self.assertTrue(accepted)
                self.assertEqual([e[1] for e in events if e[0] == "data"], [data, b"SECOND"])

    def test_random_uploads(self):
        rng = random.Random(2026)
        pieces = [b"\r\n--e\r\n", b"\r\n--e--", b"\r\n--e", b"--e", b"\r\n\r\n", b"\r\n", b"\r",
                  b"\n", b"-", b" ", b"\t", b"A: b\r\n", b"a", b":", b"\x00", b"\xff"]
        accepted = 0
        for i in range(20_000):
            body = b"".join(rng.choices(pieces, k=rng.randrange(14)))
            if i % 4:
                body = b"--e\r\n" + body
            if i % 2:
                body += b"\r\n--e--"
            cuts = [rng.randint(0, len(body)) for _ in range(rng.randrange(5))]
            expected = trace(python_multipart.MultipartParser, b"e", [body])
            accepted += expected[0]
            self.assertEqual(trace(MultipartParser, b"e", split(body, cuts)), expected, (body, cuts))
        self.assertGreater(accepted, 2_000)

    def test_adjusted_limits(self):
        for count, size in ((1, 100), (9, 100), (9, 4), (9, 5)):
            limits = {"max_header_count": count, "max_header_size": size}
            for lines in (1, 2, 9, 10):
                body = b"--e\r\n" + b"A: bc\r\n" * lines + b"\r\nx\r\n--e--"
                self.assertEqual(trace(MultipartParser, b"e", [body], **limits),
                                 trace(python_multipart.MultipartParser, b"e", [body], **limits))


class Lifetime(unittest.TestCase):
    def closed(self, parser):
        # Blood refuses a second release, so 0 means the first one happened.
        return _native._lib.mp_close(parser._parser._id) == 0

    def test_a_cut_off_upload_raises(self):
        parser = MultipartParser(b"b")
        parser.write(b"--b\r\n\r\nx\r\n--b-")
        with self.assertRaisesRegex(MultipartError, "closing boundary"):
            parser.finalize()
        self.assertTrue(self.closed(parser))

    def test_rejections_say_why(self):
        for body, reason in ((b"--x", "boundary"), (b"--b\r\nno colon\r\n", "Malformed header"),
                             (b"--b\r\n" + b"A: b\r\n" * 9, "Too many headers"),
                             (b"--b\r\nA:" + b"x" * 5000, "too long")):
            with self.subTest(reason=reason), self.assertRaisesRegex(MultipartError, reason):
                MultipartParser(b"b").write(body)
        for boundary in (b"", b"a\r", b"x" * 257):
            with self.assertRaises(MultipartError):
                MultipartParser(boundary)

    def test_many_events_take_few_calls_into_blood(self):
        body = b"--b\r\nX: y\r\n\r\n1\r\n" * 100 + b"--b--"
        with patch.object(_native._lib, "mp_batch", wraps=_native._lib.mp_batch) as calls:
            self.assertTrue(trace(MultipartParser, b"b", [body])[0])
        self.assertLess(calls.call_count, 20)

    def test_bytes_a_client_repeats_do_not_multiply_the_work(self):
        # One event for each blank line or false boundary would let a client keep a server busy.
        false_boundaries = b"\r\n--bX" * 10_000
        body = b"\r\n" * 10_000 + b"--b\r\n\r\n" + false_boundaries + b"\r\n--b--"
        pieces = []
        parser = MultipartParser(b"b", {"on_part_data": lambda data, i, j: pieces.append(data[i:j])})
        with patch.object(_native._lib, "mp_batch", wraps=_native._lib.mp_batch) as calls:
            parser.write(body)
            parser.finalize()
        self.assertEqual(b"".join(pieces), false_boundaries)
        self.assertEqual((len(pieces), calls.call_count), (1, 1))

    def test_a_failing_callback_stops_and_frees_the_parser(self):
        def fail():
            raise LookupError("stop")
        parser = MultipartParser(b"b", {"on_part_begin": fail})
        with self.assertRaisesRegex(LookupError, "stop"):
            parser.write(b"--b\r\nnot a header\r\n")
        self.assertTrue(self.closed(parser))
        with self.assertRaisesRegex(ValueError, "closed"):
            parser.finalize()

    def test_a_callback_cannot_reenter_its_parser(self):
        parser = MultipartParser(b"b", {"on_part_begin": lambda: parser.write(b"")})
        with self.assertRaisesRegex(ValueError, "callback"):
            parser.write(b"--b\r\n")
        self.assertTrue(self.closed(parser))

    def test_closing_or_dropping_a_parser_frees_it(self):
        parser = MultipartParser(b"b")
        parser.write(b"--b\r")
        parser.close()
        parser.close()
        self.assertTrue(self.closed(parser))
        dropped = MultipartParser(b"b")
        handle = dropped._parser._id
        del dropped
        gc.collect()
        self.assertEqual(_native._lib.mp_close(handle), 0)

    def test_accepts_bytes_like_chunks_only(self):
        for kind in (bytes, bytearray, memoryview):
            self.assertTrue(trace(MultipartParser, b"b", [kind(b"--b--")])[0])
        for wrong in ("--b--", 5):
            with self.assertRaises(TypeError):
                MultipartParser(b"b").write(wrong)

    def test_two_uploads_can_interleave(self):
        first, second = MultipartParser(b"a"), MultipartParser(b"b")
        first.write(b"--a\r\n\r\nx")
        second.write(b"--b--")
        second.finalize()
        first.write(b"\r\n--a--")
        first.finalize()


if __name__ == "__main__":
    unittest.main()
