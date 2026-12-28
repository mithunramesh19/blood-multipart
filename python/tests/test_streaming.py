"""read_parts: what an application sees while an upload arrives."""

import asyncio
import unittest

from blood_multipart import MultipartError, read_parts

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
                    await anext(p._events)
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


if __name__ == "__main__":
    unittest.main()
