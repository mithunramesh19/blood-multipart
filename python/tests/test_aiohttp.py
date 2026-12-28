"""aiohttp applications must get the same from the Blood reader as from aiohttp's own."""

import asyncio
import base64
import unittest
import warnings
from inspect import isawaitable
from unittest import mock

try:
    from aiohttp import BodyPartReader, FormData, MultipartReader, web
    from aiohttp.streams import StreamReader
    from aiohttp.test_utils import TestClient, TestServer, make_mocked_request
except ImportError as error:
    raise unittest.SkipTest("aiohttp is not installed") from error

from blood_multipart import MultipartError
from blood_multipart.aiohttp import blood_uploads

EDGE = b"----edge"
FORM = {"Content-Type": "multipart/form-data; boundary=----edge"}
PNG = b"\x89PNG\r\n\x1a\n\r\n------edg\r\n--" + bytes(range(256)) * 20


def upload(*parts, end=b"--\r\n"):
    return b"".join(b"--" + EDGE + b"\r\n" + head + b"\r\n\r\n" + body + b"\r\n"
                    for head, body in parts) + b"--" + EDGE + end


def named(disposition, *more):
    return b"\r\n".join((b"Content-Disposition: form-data; " + disposition, *more))


async def read_with(handler, body, step=None, blood=True, limit=1 << 30, headers=FORM):
    """Run handler on a request whose body arrives step bytes at a time."""
    content = StreamReader(mock.Mock(_reading_paused=False), 2**16, loop=asyncio.get_running_loop())
    request = make_mocked_request("POST", "/", headers=headers, payload=content, client_max_size=limit)
    request.protocol.max_headers, request.protocol.max_field_size = 128, 8190  # aiohttp's defaults

    async def send():
        for start in range(0, len(body), step or len(body)):
            content.feed_data(body[start:start + (step or len(body))])
            await asyncio.sleep(0)
        content.feed_eof()

    sending = asyncio.create_task(send())
    try:
        return await (blood_uploads(request, handler) if blood else handler(request))
    finally:
        sending.cancel()


async def all_parts(request):
    reader = await request.multipart()
    assert isinstance(reader, MultipartReader)
    out = []
    async for part in reader:
        assert isinstance(part, BodyPartReader)
        out.append((part.name, part.filename, list(part.headers.items()), await part.read(decode=True)))
    assert reader.at_eof() and await reader.next() is None
    return out


async def posted(request):
    return [(name, value if isinstance(value, (str, bytearray)) else
             (value.name, value.filename, value.content_type, value.file.read()))
            for name, value in (await request.post()).items()]


class SameAsAiohttp(unittest.IsolatedAsyncioTestCase):
    async def test_every_way_of_cutting_the_body(self):
        body = upload((named(b'name="note"'), "déjà vu".encode()),
                      (named(b'name="image"; filename="a.png"', b"Content-Type: image/png"), PNG[:90]),
                      (named(b'name="empty"; filename="b"'), b""),
                      (named(b'name="list"', b"Content-Type: application/json"), b"[1]"))
        for handler in (all_parts, posted):
            expected = await read_with(handler, body, blood=False)
            self.assertEqual(len(expected), 4)
            for step in range(1, len(body) + 5, 5):
                self.assertEqual(await read_with(handler, body, step), expected)

    async def test_odd_names_and_headers(self):
        # aiohttp warns about names it cannot read. So does this reader, through the same code.
        warnings.simplefilter("ignore", RuntimeWarning)
        for disposition in (b'name=plain; filename=a.txt', b'name="a\\"b"; filename="c\\\\d"',
                            b'name="/x"; filename="/etc/passwd"', b'name="x"; filename="\\\\srv\\a"',
                            b"name=\"u\"; filename*=UTF-8''na%C3%AFve.txt", 'name="é"; filename="日本"'.encode(),
                            b'name="a;b"; filename="c;d"', b'name="a;b"; filename="c;d;e"', b'name="\xff"; filename="\xfe"',
                            b'name="p%22q"; filename=""', b'filename="only"', b'name="x"; name="y"', b'x="1"'):
            for more in ((), (b"X-A:  \t spaced \t", b"x-a: again", b"Content-Length: 1")):
                body = upload((named(disposition, *more), b"data"))
                with self.subTest(disposition):
                    self.assertEqual(await read_with(all_parts, body, 7),
                                     await read_with(all_parts, body, 7, blood=False))

    async def test_encoded_parts_decode_chunk_by_chunk(self):
        data = PNG[:1500]
        for encoding, encoded in ((b"base64", base64.encodebytes(data)), (b"base64", base64.b64encode(data)),
                                  (b"quoted-printable", b"a=3Db=\r\nc" * 100)):
            body = upload((named(b'name="f"; filename="f"', b"Content-Transfer-Encoding: " + encoding), encoded))
            expected = await read_with(all_parts, body, blood=False)
            for step in (1, 5, 1000, None):
                self.assertEqual(await read_with(all_parts, body, step), expected)

                async def pieces(request):
                    part = await (await request.multipart()).next()
                    out = b""
                    while chunk := await part.read_chunk(50):
                        decoded = part.decode(chunk)
                        out += await decoded if isawaitable(decoded) else decoded
                    return out
                self.assertEqual(await read_with(pieces, body, step), expected[0][3])

    async def test_over_http(self):
        async def reply(request):
            return web.json_response([repr(item) for item in await posted(request)])

        replies = []
        for middlewares in ([], [blood_uploads]):
            app = web.Application(middlewares=middlewares, client_max_size=1 << 26)
            app.router.add_post("/", reply)
            async with TestClient(TestServer(app)) as client:
                got = []
                for chunked in (None, True):
                    form = FormData()
                    form.add_field("overwrite", "true")
                    form.add_field("image", PNG * 100, filename="a.png", content_type="image/png")
                    async with client.post("/", data=form, chunked=chunked) as response:
                        got.append(await response.json())
                async with client.post("/", data={"not": "multipart"}) as response:
                    got.append(await response.json())
                replies.append(got)
        self.assertEqual(replies[0], replies[1])
        self.assertEqual(len(replies[0][0]), 2)


class Reading(unittest.IsolatedAsyncioTestCase):
    async def test_chunks_arrive_early_and_keep_to_the_size(self):
        async def sizes(request):
            part = await (await request.multipart()).next()
            out = []
            while chunk := await part.read_chunk(1000):
                out.append(chunk)
            self.assertTrue(part.at_eof())
            self.assertEqual(await part.read_chunk(), b"")
            return out

        chunks = await read_with(sizes, upload((named(b'name="f"; filename="f"'), PNG)), 3000)
        self.assertEqual(b"".join(chunks), PNG)
        self.assertLessEqual(max(map(len, chunks)), 1000)

    async def test_an_unread_part_is_skipped(self):
        async def second(request):
            reader = await request.multipart()
            first = await reader.next()
            await first.read_chunk(10)
            part = await reader.next()
            return await first.read_chunk(), await part.text(), await reader.next()

        body = upload((named(b'name="f"; filename="f"'), PNG), (named(b'name="t"'), b"text"))
        for step in (1, 100, None):
            self.assertEqual(await read_with(second, body, step), (b"", "text", None))

    async def test_a_timeout_loses_nothing(self):
        """Every wait is cancelled once, at every place the body can stall."""
        body = upload((named(b'name="f"; filename="f"'), b"\r\n--one\ntwo"), (named(b'name="t"'), b"text"))

        async def patiently(content, wait):
            while True:
                task = asyncio.create_task(wait())
                await asyncio.sleep(0)
                if task.done():
                    return task.result()
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                if left:
                    content.feed_data(left.pop(0))
                else:
                    content.feed_eof()

        async def read(request):
            reader, out = await request.multipart(), []
            while part := await patiently(request.content, reader.next):
                data = b""
                while chunk := await patiently(request.content, part.read_chunk if method == "chunk" else part.readline):
                    data += chunk
                out.append((part.name, data))
            return out

        for method in ("chunk", "line"):
            for step in (1, 3, 50):
                left = [body[i:i + step] for i in range(0, len(body), step)]
                content = StreamReader(mock.Mock(_reading_paused=False), 2**16, loop=asyncio.get_running_loop())
                request = make_mocked_request("POST", "/", headers=FORM, payload=content)
                request.protocol.max_field_size = 8190
                self.assertEqual(await blood_uploads(request, read), [("f", b"\r\n--one\ntwo"), ("t", b"text")])

    async def test_a_cancelled_read_cannot_return_half_a_part(self):
        async def read(request):
            part = await (await request.multipart()).next()
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(part.read(), 0.01)
            request.content.feed_data(body[-30:])
            request.content.feed_eof()
            await part.read()

        body = upload((named(b'name="f"; filename="f"'), PNG))
        content = StreamReader(mock.Mock(_reading_paused=False), 2**16, loop=asyncio.get_running_loop())
        content.feed_data(body[:-30])
        request = make_mocked_request("POST", "/", headers=FORM, payload=content)
        request.protocol.max_field_size = 8190
        with self.assertRaisesRegex(MultipartError, "earlier read"):
            await blood_uploads(request, read)

    async def test_a_part_that_lost_bytes_never_passes_for_a_short_file(self):
        reads = (lambda p: p.read(), lambda p: p.read_chunk(), lambda p: p.readline(), lambda p: p.text())

        async def interrupted_skip(request):
            reader = await request.multipart()
            part = await reader.next()
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(reader.next(), 0.01)
            request.content.feed_data(body[60:])
            request.content.feed_eof()
            for read in reads * 2:
                with self.assertRaises(MultipartError):
                    await read(part)
            self.assertEqual((await reader.next()).name, "b")
            self.assertEqual(await part.read(), b"")  # As in aiohttp, once the skip is finished.

        async def over_the_limit(request):
            reader = await request.multipart()
            part = await reader.next()
            with self.assertRaises(web.HTTPRequestEntityTooLarge):
                await part.read()
            for read in reads:
                with self.assertRaises(MultipartError):
                    await read(part)
            after = await reader.next()
            self.assertEqual(await after.read(), b"ok")
            with self.assertRaises(MultipartError):
                await part.read()
            self.assertEqual(await after.read(), b"")  # It was read to its end.

        body = upload((named(b'name="a"'), b"x" * 40), (named(b'name="b"'), b"ok"))
        content = StreamReader(mock.Mock(_reading_paused=False), 2**16, loop=asyncio.get_running_loop())
        content.feed_data(body[:60])
        request = make_mocked_request("POST", "/", headers=FORM, payload=content, client_max_size=1 << 30)
        request.protocol.max_field_size = 8190
        await blood_uploads(request, interrupted_skip)
        for step in (None, 1, 7):
            await read_with(over_the_limit, body, step, limit=10)

    async def test_a_form_cannot_be_read_again_from_the_middle(self):
        async def read(request):
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(request.post(), 0.01)
            request.content.feed_data(body[-60:])
            request.content.feed_eof()
            await request.post()

        body = upload(*((named(b'name="t%d"' % i), b"text") for i in range(3)))
        content = StreamReader(mock.Mock(_reading_paused=False), 2**16, loop=asyncio.get_running_loop())
        content.feed_data(body[:-60])
        request = make_mocked_request("POST", "/", headers=FORM, payload=content)
        request.protocol.max_field_size = 8190
        with self.assertRaisesRegex(MultipartError, "already read"):
            await blood_uploads(request, read)

    async def test_empty_uploads_never_block_the_server(self):
        async def answer(request):
            try:
                return web.json_response(len(await all_parts(request)))
            except MultipartError:
                return web.Response(status=400)

        app = web.Application(middlewares=[blood_uploads])
        app.router.add_post("/", answer)
        async with TestClient(TestServer(app)) as client:
            for _ in range(3):  # aiohttp shares one empty body between requests.
                self.assertEqual((await client.post("/", data=b"", headers=FORM)).status, 400)
            self.assertEqual((await client.post("/", data=upload((named(b'name="a"'), b"x")), headers=FORM)).status, 200)

    async def test_nothing_follows_a_refused_part(self):
        async def read(request):
            reader = await request.multipart()
            for _ in range(3):
                with self.assertRaises(MultipartError):
                    await reader.next()

        nested = named(b'name="n"', b"Content-Type: multipart/mixed; boundary=x")
        await read_with(read, upload((nested, b"x"), (named(b'name="a"'), b"y")))

    async def test_text_that_hides_every_part_is_refused(self):
        body = b"x" + upload((named(b'name="f"; filename="f"'), b"lost"))
        for handler in (all_parts, posted):
            with self.assertRaises(MultipartError):
                await read_with(handler, body, 7)

    async def test_lines(self):
        async def lines(request):
            part = await (await request.multipart()).next()
            return [line async for line in aiter_lines(part)]

        async def aiter_lines(part):
            while line := await part.readline():
                yield line

        body = upload((named(b'name="f"; filename="f"'), b"one\r\n\r\ntwo\nlast"))
        for step in (1, 5, None):
            self.assertEqual(await read_with(lines, body, step), [b"one\r\n", b"\r\n", b"two\n", b"last"])

    async def test_endless_lines_and_base64_groups_are_refused(self):
        async def read(request):
            part = await (await request.multipart()).next()
            total = 0
            while chunk := await getattr(part, method)():
                total += len(chunk)
            return total

        async def refused(request):
            part = await (await request.multipart()).next()
            with self.assertRaises(MultipartError):
                await getattr(part, method)()
            for again in (part.read, part.read_chunk, part.readline):
                with self.assertRaisesRegex(MultipartError, "earlier read"):
                    await again()

        method = "readline"
        longest = b"x" * (2**17 - 1) + b"\n"
        for step in (None, 1000, 65536):
            body = upload((named(b'name="f"'), longest * 2))
            self.assertEqual(await read_with(read, body, step), 2**18)
            await read_with(refused, upload((named(b'name="f"'), b"x" + longest)), step)

        method = "read_chunk"
        head = named(b'name="f"', b"Content-Transfer-Encoding: base64")
        self.assertEqual(await read_with(read, upload((head, b"Y" + b"\n" * 1000 + b"WJj")), 100), 1004)
        gap = upload((head, b"Y" + b"\n" * 100_000 + b"WJj"))
        await read_with(refused, gap, 1000)
        # Read whole, it needs no cutting.
        ((_, _, _, data),) = await read_with(all_parts, gap, 1000)
        self.assertEqual(data, b"abc")

    async def test_charset_field(self):
        body = upload((named(b'name="_charset_"'), b"latin-1"), (named(b'name="t"'), b"\xe9t\xe9"))
        self.assertEqual(await read_with(posted, body, 3), [("t", "été")])

    async def test_size_limit(self):
        body = upload((named(b'name="f"; filename="f"'), PNG))
        for handler in (all_parts, posted):
            with self.assertRaises(web.HTTPRequestEntityTooLarge):
                await read_with(handler, body, 1000, limit=2000)

    async def test_refused_uploads(self):
        good = named(b'name="f"; filename="f"')
        bad = [upload((good, PNG))[:cut] for cut in (1, 40, 100, 1000, -5)]
        bad += [upload((good + b"\r\n" + more, b"x")) for more in (
            b'Content-Disposition: form-data; name="g"', b"X: a\0b", b"no colon",
            b"Content-Type: multipart/mixed; boundary=b", b"X: " + b"a" * 9000, b"\r\n".join([b"X: a"] * 16))]
        for body in bad:
            for handler in (all_parts, posted):
                with self.subTest(body[:200]), self.assertRaises(MultipartError):
                    await read_with(handler, body, 500)

    async def test_the_request_is_left_as_it_was(self):
        async def fail(request):
            self.assertIn("multipart", vars(request))
            seen.append(request)
            raise RuntimeError("from the handler")

        seen = []
        with self.assertRaisesRegex(RuntimeError, "from the handler"):
            await read_with(fail, upload())
        self.assertNotIn("multipart", vars(seen[0]))


if __name__ == "__main__":
    unittest.main()
