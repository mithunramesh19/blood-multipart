"""read_parts: what an application sees while an upload arrives."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import gc
import random
import re
import sys
import unittest

import python_multipart
from python_multipart.exceptions import FormParserError

from blood_multipart import MultipartError, MultipartParser, read_parts

TYPE = 'multipart/form-data; boundary="b"'


def part(name, body, filename=None):
    extra = f'; filename="{filename}"\r\nContent-Type: text/plain' if filename else ""
    return f'--b\r\nContent-Disposition: form-data; name="{name}"{extra}\r\n\r\n'.encode() + body + b"\r\n"


async def chunks(*items):
    for item in items:
        yield item


async def collect(*items):
    return [(p.name, p.filename, await p.read(1000)) async for p in read_parts(TYPE, chunks(*items))]


class Streaming(unittest.IsolatedAsyncioTestCase):
    async def test_fields_and_files_at_every_read_size(self):
        body = part("note", b"hi") + part("empty", b"") + part("f", b"\r\n--x\x00", "a.txt") + b"--b--\r\nbye"
        expected = [("note", None, b"hi"), ("empty", None, b""), ("f", "a.txt", b"\r\n--x\x00")]
        for size in range(1, len(body) + 1):
            pieces = [body[i:i + size] for i in range(0, len(body), size)]
            self.assertEqual(await collect(*pieces), expected)

    async def test_names_and_headers(self):
        body = part("a;b", b"", 'caf\u00e9 \\"1\\" \\\\ x.txt') + b"--b\r\nX-Id: 7\r\n\r\n\r\n--b--"
        parts = [p async for p in read_parts(TYPE, chunks(body))]
        self.assertEqual((parts[0].name, parts[0].filename), ("a;b", 'caf\u00e9 "1" \\ x.txt'))
        self.assertEqual(parts[0].content_type, "text/plain")
        self.assertEqual((parts[1].name, parts[1].headers), (None, {"x-id": "7"}))

    async def test_a_part_is_delivered_before_the_upload_ends(self):
        first_done = asyncio.Event()

        async def upload():
            yield part("a", b"one") + b"--b\r\n"
            # The sender waits for the application, so reading ahead would hang here.
            await asyncio.wait_for(first_done.wait(), 5)
            yield part("b", b"two")[5:] + b"--b--"

        seen = []
        async for p in read_parts(TYPE, upload()):
            seen.append(await p.read(10))
            first_done.set()
        self.assertEqual(seen, [b"one", b"two"])

    async def test_a_skipped_part_does_not_leak_into_the_next(self):
        parts = read_parts(TYPE, chunks(part("a", b"x" * 50), part("b", b"y") + b"--b--"))
        self.assertEqual([p.name async for p in parts], ["a", "b"])

    async def test_a_cut_off_upload_raises_at_its_end(self):
        seen = []
        with self.assertRaisesRegex(MultipartError, "closing boundary"):
            async for p in read_parts(TYPE, chunks(part("a", b"one") + b"--b-")):
                async for piece in p:
                    seen.append(piece)
        self.assertEqual(seen, [b"one"])

    async def test_a_caught_error_cannot_pass_for_a_complete_upload(self):
        with self.assertRaises(MultipartError):
            async for p in read_parts(TYPE, chunks(part("a", b"one") + b"--b\r\nbad\r\n")):
                try:
                    async for _ in p:
                        pass
                    await p._upload.more()
                except MultipartError:
                    pass

    async def test_leaving_early_stops_reading_the_upload(self):
        closed = asyncio.Event()

        async def upload():
            try:
                yield part("a", b"one")
                self.fail("Read on after the application stopped")
            finally:
                closed.set()

        async def consume(source):
            async for _ in read_parts(TYPE, source):
                raise asyncio.CancelledError

        source = upload()
        with self.assertRaises(asyncio.CancelledError):
            await consume(source)
        await source.aclose()
        self.assertTrue(closed.is_set())

    async def test_limits(self):
        with self.assertRaisesRegex(MultipartError, "larger than 2 bytes"):
            async for p in read_parts(TYPE, chunks(part("a", b"one") + b"--b--")):
                await p.read(2)
        with self.assertRaisesRegex(MultipartError, "Too many headers"):
            async for _ in read_parts(TYPE, chunks(part("a", b"", "f")), max_header_count=1):
                pass

    async def test_other_content_types_are_refused(self):
        for value in ("application/json", "multipart/form-data", "text/plain; boundary=b"):
            with self.subTest(value=value), self.assertRaises(MultipartError):
                async for _ in read_parts(value, chunks()):
                    pass

    async def test_an_earlier_part_cannot_be_read_late(self):
        kept = []
        async for p in read_parts(TYPE, chunks(part("a", b"one"), part("b", b"two") + b"--b--")):
            kept.append(p)
            if len(kept) == 2:
                self.assertEqual(await p.read(10), b"two")
                with self.assertRaisesRegex(MultipartError, "before asking for the next"):
                    await kept[0].read(10)

    async def test_a_part_kept_after_leaving_the_loop_cannot_pass_for_a_short_file(self):
        parts = read_parts(TYPE, chunks(part("a", b"one" * 50)[:-20], b"rest"))
        async for kept in parts:
            break
        await parts.aclose()
        for wait in (kept.read(1000), anext(parts)):
            with self.assertRaisesRegex(MultipartError, "closed"):
                await wait

    async def test_a_part_can_be_read_after_leaving_the_loop(self):
        async def slow(*items):
            for chunk in items:
                await asyncio.sleep(0.001)
                yield chunk

        start = part("a", b"one" * 50)[:-20]
        async for kept in read_parts(TYPE, slow(start, b"rest", b"\r\n--b--")):
            break
        self.assertEqual(await kept.read(1000), (b"one" * 50)[:-18] + b"rest")
        async for kept in read_parts(TYPE, slow(start, b"rest")):
            break
        with self.assertRaises(MultipartError):
            await kept.read(1000)

    async def test_read_limits_across_chunks(self):
        body = part("a", b"0123456789") + b"--b--"
        for size in range(1, len(body) + 1):
            pieces = [body[i:i + size] for i in range(0, len(body), size)]
            async for p in read_parts(TYPE, chunks(*pieces)):
                self.assertEqual(await p.read(10), b"0123456789")
            with self.assertRaisesRegex(MultipartError, "larger than 9 bytes"):
                async for p in read_parts(TYPE, chunks(*pieces)):
                    await p.read(9)

    async def test_a_source_that_breaks_cannot_pass_for_a_complete_upload(self):
        async def broken():
            yield part("a", b"one" * 50)[:-20]
            raise ConnectionError

        with self.assertRaisesRegex(MultipartError, "not read to its end"):
            async for p in read_parts(TYPE, broken()):
                with self.assertRaises(ConnectionError):
                    await p.read(1000)

    async def test_good_parts_before_a_problem_arrive_and_then_it_raises(self):
        seen = []
        body = part("a", b"one") + b"--b\r\nX: 1\r\n\r\ntwo\r\n--b oops"
        with self.assertRaisesRegex(MultipartError, "Expected a boundary"):
            async for p in read_parts(TYPE, chunks(body)):
                seen.append(await p.read(10))
        self.assertEqual(seen, [b"one"])


def reference(body):
    """What python-multipart finds: a list of (headers, body), or None if it refuses."""
    parts, field, value, done = [], bytearray(), bytearray(), []

    def header():
        parts[-1][0][bytes(field).decode().lower()] = bytes(value).decode("utf-8", "replace")
        field.clear()
        value.clear()

    parser = python_multipart.MultipartParser(b"b", {
        "on_part_begin": lambda: parts.append(({}, bytearray())),
        "on_header_field": lambda b, i, j: field.extend(b[i:j]),
        "on_header_value": lambda b, i, j: value.extend(b[i:j]),
        "on_header_end": header,
        "on_part_data": lambda b, i, j: parts[-1][1].extend(b[i:j]),
        "on_end": lambda: done.append(True),
    })
    try:
        parser.write(body)
        parser.finalize()
    except FormParserError:
        return None
    return parts if done else None


def parameter(headers, name):
    """Read one Content-Disposition parameter the slow way, from the whole header."""
    found = None
    value = headers.get("content-disposition", "")
    # An unescaped backslash before a closing quote, written the escaped way.
    value = re.sub(r'(?<!\\)((?:\\\\)*)\\"(?=\s*$)', r'\1\\\\"', value)
    pattern = r';\s*([^\s=;]+)\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^\s;]*))'
    for key, quoted, plain in re.findall(pattern, value):
        if key.lower() == name:
            found = re.sub(r'\\(["\\])', r"\1", quoted) or plain
    return found


class Timeouts(unittest.IsolatedAsyncioTestCase):
    class Slow:
        """A source that can be asked again after a cancelled wait."""

        def __init__(self, *items):
            self.queue = asyncio.Queue()
            self.send(*items)

        def send(self, *items):
            for item in items:
                self.queue.put_nowait(item)

        def __aiter__(self):
            return self

        async def __anext__(self):
            if (item := await self.queue.get()) is None:
                raise StopAsyncIteration
            return item

    async def test_asking_again_for_a_chunk(self):
        source = self.Slow(part("f", b"one")[:-2])
        async for p in read_parts(TYPE, source):
            self.assertEqual(await anext(p), b"one")
            for _ in range(2):
                with self.assertRaises(TimeoutError):
                    await asyncio.wait_for(anext(p), 0.01)
            source.send(b"two\r\n--b--", None)
            self.assertEqual([c async for c in p], [b"two"])

    async def test_a_generator_that_was_cancelled_is_a_cut_off_upload(self):
        async def stalls():
            yield part("f", b"one")[:-2]
            await asyncio.sleep(60)

        with self.assertRaisesRegex(MultipartError, "before its closing boundary"):
            async for p in read_parts(TYPE, stalls()):
                await anext(p)
                with self.assertRaises(TimeoutError):
                    await asyncio.wait_for(anext(p), 0.01)

    async def test_a_cancelled_read_cannot_return_half_a_part(self):
        source = self.Slow(part("f", b"one")[:-2])
        with self.assertRaisesRegex(MultipartError, "not read to its end"):
            async for p in read_parts(TYPE, source):
                with self.assertRaises(TimeoutError):
                    await asyncio.wait_for(p.read(100), 0.01)
                source.send(b"two\r\n--b--", None)
                await p.read(100)


    async def test_asking_again_for_the_next_part(self):
        source = self.Slow(part("a", b"one" * 9)[:-5])
        parts = read_parts(TYPE, source)
        await anext(parts)
        for more in (part("a", b"one" * 9)[-5:-1], b"\n--b\r\nContent-Disposition: form-data; na"):
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(anext(parts), 0.01)
            source.send(more)
        with self.assertRaises(TimeoutError):
            await asyncio.wait_for(anext(parts), 0.01)
        source.send(b'me="b"\r\n\r\ntwo\r\n--b--', None)
        self.assertEqual([(p.name, await p.read(9)) async for p in parts], [("b", b"two")])
        self.assertEqual([p async for p in parts], [])

    async def test_a_part_that_was_partly_skipped_never_passes_for_a_short_file(self):
        for limit in (None, 2):
            source = self.Slow(part("a", b"first")[:-2])
            parts = read_parts(TYPE, source)
            first = await anext(parts)
            if limit:
                with self.assertRaisesRegex(MultipartError, "larger than 2"):
                    await first.read(limit)
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(anext(parts), 0.01)
            source.send(b"second\r\n" + part("b", b"") + b"--b--", None)
            for _ in range(2):
                with self.assertRaises(MultipartError):
                    await first.read(999)
                with self.assertRaises(MultipartError):
                    await anext(first)
            self.assertEqual([p.name async for p in parts], ["b"])
            with self.assertRaises(MultipartError):
                await first.read(999)

    async def test_an_earlier_part_over_its_limit_stays_refused(self):
        first = None
        async for p in read_parts(TYPE, chunks(part("a", b"0123") + part("b", b"") + b"--b--")):
            if first is None:
                first = p
                with self.assertRaises(MultipartError):
                    await p.read(2)
        with self.assertRaisesRegex(MultipartError, "larger than 2"):
            await first.read(999)

    async def test_an_earlier_part_read_to_its_end_still_ends_normally(self):
        parts = [(p, await p.read(9)) async for p in read_parts(TYPE, chunks(part("a", b"0123"), b"--b--"))]
        self.assertEqual([await p.read(9) for p, _ in parts], [b""])

    async def test_endless_empty_chunks_do_not_block_other_tasks(self):
        async def source():
            while True:
                yield b""

        with self.assertRaises(TimeoutError):
            await asyncio.wait_for(anext(read_parts(TYPE, source())), 0.05)

    async def test_nothing_is_handed_out_after_closing(self):
        parts = read_parts(TYPE, chunks(part("a", b"1") + part("b", b"2") + b"--b--"))
        first = await anext(parts)
        await parts.aclose()
        for _ in range(2):
            with self.assertRaises(MultipartError):
                await anext(parts)
        self.assertEqual(first.name, "a")

    async def test_an_interrupted_loop_never_ends_as_if_complete(self):
        async def stalls():
            yield part("f", b"one")
            await asyncio.sleep(60)

        async def breaks():
            yield part("f", b"one")
            raise OSError("The connection was lost")

        async def is_cancelled():
            yield part("f", b"one")
            raise asyncio.CancelledError

        for source, error in ((stalls, TimeoutError), (breaks, OSError), (is_cancelled, asyncio.CancelledError)):
            parts = read_parts(TYPE, source())
            await anext(parts)
            with self.subTest(source.__name__):
                try:
                    async with asyncio.timeout(0.01):
                        await anext(parts)
                    self.fail("There is no second part")
                except error:
                    pass
                for _ in range(2):
                    with self.assertRaises(MultipartError):
                        async for _ in parts:
                            pass

    async def test_a_part_over_the_limit_stays_refused(self):
        async for p in read_parts(TYPE, chunks(part("a", b"0123")[:-3], b"3456" + part("b", b"")[-2:] + b"--b--")):
            for limit in (2, 100):
                with self.assertRaisesRegex(MultipartError, "larger than 2 bytes"):
                    await p.read(limit)


class SameAsPython(unittest.IsolatedAsyncioTestCase):
    """read_parts takes a different way through the parser than the callbacks, so compare it too."""

    def random_body(self, rng):
        values = [b"form-data", b'; name="', b'; filename="', b'"', b"a.txt", b"\\", b" ", b";", b"=",
                  b"; name=x", b"\xc3\xa9", b"\xff", b"\t", b"; NAME=\"q\""]
        texts = [b"\r\n--b", b"--b", b"\r\n", b"\r", b"\n", b"-", b"x" * 40, b"\x00\xff"]
        body = b""
        for _ in range(rng.randrange(1, 5)):
            body += b"--b\r\n"
            for _ in range(rng.randrange(4)):
                name = rng.choice([b"Content-Disposition", b"content-disposition", b"Content-Type", b"X-Id"])
                if rng.random() < 0.5:
                    value = b'form-data; name="%s"' % rng.choice([b"", b"n", b"\xe2\x82", b"a b", b'a\\"b'])
                    value += rng.choice([b"", b'; filename="f"', b'; filename=""', b"; filename=f", b" "])
                else:
                    value = b"".join(rng.choices(values, k=rng.randrange(6)))
                body += name + b":" + b" " * rng.randrange(3) + value + b"\r\n"
            body += b"\r\n" + b"".join(rng.choices(texts, k=rng.randrange(5))) + b"\r\n"
        return body + rng.choice([b"--b--", b"--b--", b"--b--\r\nbye", b"--b-", b""])

    async def test_backslash_before_the_closing_quote(self):
        for value, names in ((b'name="f"; filename="dir\\"', ("f", "dir\\")),
                             # An escaped quote must not end the file name and start another name.
                             (b'name="f"; filename="x\\"; name="; a="y"', ("f", 'x"; name=')),
                             (b'name="f"; filename="a\\"b\\"', ("f", 'a"b\\')),
                             (b'name="a\\\\"; filename="f"', ("a\\", "f")),
                             # What curl sends for the name  a"; filename="b
                             (b'name="a\\"; filename=\\"b"', ('a"; filename="b', None))):
            body = b"--b\r\nContent-Disposition: form-data; " + value + b"\r\n\r\nx\r\n--b--"
            with self.subTest(value):
                parts = [(p.name, p.filename) async for p in read_parts(TYPE, chunks(body))]
                self.assertEqual(parts, [names])

    async def test_escaped_names_come_back_exactly(self):
        rng = random.Random(3)
        for _ in range(3_000):
            names = tuple("".join(rng.choices(['"', "\\", ";", "; name=", '; a="', "=", "x", " "], k=rng.randrange(7)))
                          for _ in range(2))
            name, filename = (n.replace("\\", "\\\\").replace('"', '\\"') for n in names)
            header = f'Content-Disposition: form-data; name="{name}"; filename="{filename}"' + rng.choice(["", '; a="y"'])
            body = b"--b\r\n" + header.encode() + b"\r\n\r\nx\r\n--b--"
            parts = [(p.name, p.filename) async for p in read_parts(TYPE, chunks(body))]
            self.assertEqual(parts, [names], header)

    async def test_parts_after_a_damaged_first_boundary_are_not_lost_silently(self):
        with self.assertRaises(MultipartError):
            async for _ in read_parts(TYPE, chunks(b"x--b\r\nA: b\r\n\r\nlost\r\n--b--")):
                self.fail("There is no part to report")

    async def test_random_uploads(self):
        rng = random.Random(7)
        accepted = 0
        for _ in range(8_000):
            body = self.random_body(rng)
            cuts = sorted(rng.randint(0, len(body)) for _ in range(rng.randrange(6)))
            pieces = [body[a:b] for a, b in zip([0, *cuts], [*cuts, len(body)])]
            expected = reference(body)
            if expected is not None:
                accepted += 1
                expected = [(headers, bytes(data), parameter(headers, "name"), parameter(headers, "filename"),
                             headers.get("content-type")) for headers, data in expected]
            try:
                found = []
                async for p in read_parts(TYPE, chunks(*pieces)):
                    data = await p.read(10_000)
                    found.append((p.headers, data, p.name, p.filename, p.content_type))
            except MultipartError:
                found = None
            self.assertEqual(found, expected, (body, cuts))
        self.assertGreater(accepted, 2_000)


class Native(unittest.TestCase):
    """The C layer between Blood and Python."""

    BODY = b"".join(part(f"n{i}", b"x" * i, "f") for i in range(200)) + b"--b--"

    def parse(self, body):
        async def run():
            return [(p.name, len(await p.read(len(body)))) async for p in read_parts(TYPE, chunks(body))]
        return asyncio.run(run())

    def test_nothing_is_left_behind(self):
        def blocks():
            for _ in range(20):
                self.parse(self.BODY)
                MultipartParser(b"b").write(self.BODY)
            gc.collect()
            return sys.getallocatedblocks()
        blocks()
        before = blocks()
        self.assertLess(blocks() - before, 200)  # One forgotten object per part would be 8,000.

    def test_threads_can_parse_large_chunks_at_once(self):
        # Above 64 KiB, Blood runs without Python's lock.
        body = part("big", bytes(range(256)) * 8000, "f") + b"--b--"
        with ThreadPoolExecutor(4) as pool:
            for found in pool.map(self.parse, [body] * 40):
                self.assertEqual(found, [("big", 256 * 8000)])


if __name__ == "__main__":
    unittest.main()
