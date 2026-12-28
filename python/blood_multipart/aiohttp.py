"""Read uploads in an aiohttp application, such as ComfyUI, with the Blood parser.

One line covers every handler that calls request.multipart() or request.post():

    app = web.Application(middlewares=[blood_uploads])

A handler can also call `await multipart(request)` itself. Both give aiohttp's own
kinds of reader, so the code that reads the parts stays as it is. Parts that are
themselves multipart, or have more than 16 headers, are refused. A part raises when
read() has failed on it before, or when a timeout stopped next() halfway through skipping it:
what is left must not pass for the whole part. After a finished skip it reads as empty, as
in aiohttp.
"""

import re
from asyncio import CancelledError
from functools import partial
from inspect import isawaitable

from aiohttp import BodyPartReader, MultipartReader, web
from multidict import CIMultiDict, CIMultiDictProxy

from ._native import BEGINS, ENDS, NOT_PLAIN, MultipartError, NativeParser
from .streaming import _Upload

# What aiohttp refuses in a header value: every control character except a tab.
_CONTROL = re.compile(rb"[\x00-\x08\x0a-\x1f\x7f]")
_ONCE = {"content-disposition", "content-type", "content-transfer-encoding", "content-length"}
# Headers cut in half are read again when the rest arrives, so aiohttp's limit of 128
# would let a slow client cost several times the CPU time. Browsers send two or three.
_MAX_HEADERS = 16
# How far one group of four base64 characters may be spread out by other characters.
_MAX_GROUP = 1024
_NOT_BASE64 = re.compile(rb"[^A-Za-z0-9+/=]")


def _read_headers(lines):
    headers = CIMultiDict()
    for line in lines.split(b"\r\n")[:-1]:
        name, _, value = line.partition(b":")
        name = name.decode("ascii")
        if _CONTROL.search(value):
            raise MultipartError(f"Control character in the header {name}")
        if name in headers and name.lower() in _ONCE:
            # Two readers could each believe a different one.
            raise MultipartError(f"Repeated header {name}")
        headers.add(name, value.strip(b" \t").decode("utf-8", "surrogateescape"))
    return CIMultiDictProxy(headers)


def _whole_groups(encoding, data):
    """How many bytes of data can be decoded without the bytes that follow."""
    if encoding == "base64":
        # Four characters make three bytes. Line breaks in between do not count.
        extra = len(_NOT_BASE64.sub(b"", data)) % 4
        end = len(data)
        while extra:
            end -= 1
            extra -= not _NOT_BASE64.match(data, end)
        return end
    # quoted-printable: an escape is = and two more characters.
    escape = data.rfind(b"=", -2)
    return len(data) if escape < 0 else escape


class BloodPart(BodyPartReader):
    """One field or file. text(), json(), form() and decode() are aiohttp's own."""

    def __init__(self, reader, record):
        flags, _, self._body, lines, self._name, self._filename, _ = record
        super().__init__(reader._boundary, _read_headers(lines), reader._content,
                         subtype="form-data", default_charset=reader._default_charset)
        self._upload = reader._upload
        self._too_large = reader._too_large
        # aiohttp's own limit: 128 KiB in 3.11, and 512 KiB in a 3.14 server.
        self._max_line = getattr(reader._content, "_high_water", 2**17)
        self._taken = 0
        self._ended = flags & ENDS
        self._failed = self._skipping = False
        # aiohttp strips leading slashes and has its own reading of rarer spellings.
        values = f"{self._name}\n{self._filename}"
        self._plain = not flags & NOT_PLAIN and not re.search(r"^/|[\\;\ufffd]", values, re.M)
        encoding = self.headers.get("Content-Transfer-Encoding", "").lower()
        self._encoding = encoding if encoding in ("base64", "quoted-printable") else None

    @property
    def name(self):
        return self._name if self._plain else super().name

    @property
    def filename(self):
        return self._filename if self._plain else super().filename

    async def _fill(self):
        """Wait until there are unread bytes. Return False at the end of the part."""
        while self._taken == len(self._body):
            if self._ended:
                self._at_eof = True
                self._body, self._taken = b"", 0
                return False
            # Let go of the old bytes before waiting for new ones.
            self._body, self._taken = b"", 0
            await self._more()
        return True

    async def _more(self):
        record = next(self._upload.records, None) or await self._upload.more()
        self._ended = record[0] & ENDS
        self._body = self._body[self._taken:] + record[2] if self._body else record[2]
        self._taken = 0

    def _check_whole(self):
        if self._failed:
            raise MultipartError("An earlier read of this part failed")
        if self._skipping:
            raise MultipartError("Part of this field or file was already skipped")

    async def release(self):
        """Skip the rest of the part."""
        await self._skip()
        self._skipping = False

    async def _skip(self):
        if self._at_eof:
            return
        self._skipping = True  # First, because a timeout can stop this halfway.
        self._body, self._taken = b"", 0
        while not self._ended:
            record = next(self._upload.records, None) or await self._upload.more()
            self._ended = record[0] & ENDS
        self._at_eof = True

    async def read_chunk(self, size=8192):
        """Return up to size bytes as soon as there are any, and b"" at the end.

        aiohttp's own reader cuts the part up differently. So read until b"", and do not
        count on a fixed number of chunks.
        """
        if size < 1:
            raise ValueError("size must be at least 1")
        self._check_whole()
        if self._at_eof or not await self._fill():
            return b""
        if self._encoding:
            return await self._read_encoded(max(size, 4))
        start, end = self._taken, self._taken + size
        self._taken = min(end, len(self._body))
        # A slice of a whole bytes object is the same object, not a copy.
        return self._body[start:end]

    async def _read_encoded(self, size):
        # The application decodes each chunk on its own, so never split a group.
        while True:
            chunk = self._body[self._taken:self._taken + size]
            last = self._ended and self._taken + len(chunk) == len(self._body)
            count = len(chunk) if last else _whole_groups(self._encoding, chunk)
            if count:
                self._taken += count
                return chunk[:count]
            if len(chunk) > _MAX_GROUP:
                self._failed = True
                raise MultipartError("Too many other characters inside a group of base64")
            if len(chunk) == size:
                size *= 2  # Nothing but line breaks around one group.
            else:
                await self._more()

    async def read(self, *, decode=False):
        """Return the whole part. Raise if it is over the application's client_max_size."""
        self._check_whole()
        data = bytearray()
        try:
            while not self._at_eof and await self._fill():
                data += self._body[self._taken:] if self._taken else self._body
                self._taken = len(self._body)
                self._too_large(len(data))
            if decode and data:
                data = self.decode(data)
                # A coroutine in aiohttp 3.13, a plain method before and after.
                if isawaitable(data):
                    data = await data
        except BaseException as error:
            # The bytes so far are lost, so the rest must not pass for the whole part.
            self._failed = True
            if isinstance(error, CancelledError):
                self._upload.give_up()
            raise
        return data

    async def readline(self):
        """Return the next line with its line break, and b"" at the end.

        As in aiohttp, a line over twice the stream's buffer limit is an error.
        """
        self._check_whole()
        if self._at_eof or not await self._fill():
            return b""
        pieces, size = [], 0
        while True:
            end = self._body.find(b"\n", self._taken) + 1
            pieces.append(self._body[self._taken:end or None])
            size += len(pieces[-1])
            if size > self._max_line:
                self._failed = True
                raise MultipartError(f"A line is longer than {self._max_line} bytes")
            self._taken += len(pieces[-1])
            if end or self._ended:
                return b"".join(pieces)
            self._body, self._taken = b"", 0
            try:
                await self._more()
            except BaseException:
                # After a timeout the line can be asked for again, so put its start back.
                self._body = b"".join(pieces)
                raise


class _Chunks:
    """The body as the socket delivered it. iter_any() would join large chunks, which copies.

    Not a generator: a timeout while waiting would end one, and the upload with it.
    """

    def __init__(self, content):
        self._content = content

    def __aiter__(self):
        return self

    async def __anext__(self):
        while True:
            chunk, more = await self._content.readchunk()
            if len(chunk) < 1024:
                # A client can send the body a few bytes at a time. Take what else is here.
                chunk += self._content.read_nowait()
            if chunk:
                return chunk
            # An empty body is one object that all requests share. From the second request on
            # it says that more is coming, forever.
            if not more or self._content.at_eof():
                raise StopAsyncIteration


class BloodReader(MultipartReader):
    """The parts of one multipart/form-data upload, in order."""

    def __init__(self, headers, content, *, client_max_size=0, max_field_size=8190):
        super().__init__(headers, content)
        if self._mimetype.subtype != "form-data":
            raise ValueError("Expected multipart/form-data")
        self._limit = client_max_size
        parser = NativeParser(self._boundary[2:], _MAX_HEADERS, max_field_size)
        self._upload = _Upload(parser, _Chunks(content))

    def _too_large(self, size):
        if 0 < self._limit < size:
            raise web.HTTPRequestEntityTooLarge(max_size=self._limit, actual_size=size)

    async def next(self):
        """Return the next part, or None at the end. Skips what is left of the current one."""
        try:
            while not self._at_eof:
                if self._last_part is not None:
                    await self._last_part._skip()
                record = next(self._upload.records, None) or await self._upload.more()
                if record and not record[0] & BEGINS:
                    continue
                if self._last_part is not None:
                    self._last_part._skipping = False
                    self._last_part = None
                if record is None:
                    self._at_eof = True
                    break
                part = BloodPart(self, record)
                if part.headers.get("Content-Type", "").lower().startswith("multipart/"):
                    raise MultipartError("A part that is itself multipart is not supported")
                if part.name != "_charset_":
                    self._last_part = part
                    return part
                # RFC 7578 section 4.6: this field names the encoding of the others.
                charset = b""
                try:
                    while chunk := await part.read_chunk(32):
                        charset += chunk
                        if len(charset) > 31:
                            raise MultipartError("Invalid default charset")
                except CancelledError:
                    self._upload.give_up()
                    raise
                self._default_charset = charset.strip().decode("ascii", "replace")
                self._last_part = part
            return None
        except CancelledError:
            raise
        except BaseException:
            # A refused part must not be left out as if the upload never had it.
            self._upload.give_up()
            raise


async def multipart(request):
    """Like request.multipart(), for a multipart/form-data request that nobody has started to read."""
    if getattr(request.content, "_cursor", 0):
        # Say post() was cancelled and is called again: the parts already read would be missing.
        raise MultipartError("Part of this upload was already read")
    return BloodReader(request.headers, request.content, client_max_size=request.client_max_size,
                       max_field_size=getattr(request.protocol, "max_field_size", 8190))


@web.middleware
async def blood_uploads(request, handler):
    """Make request.multipart() and request.post() read form uploads with Blood."""
    if request.content_type != "multipart/form-data":
        return await handler(request)
    # Only this request changes. aiohttp's post() calls multipart() itself.
    vars(request)["multipart"] = partial(multipart, request)
    try:
        return await handler(request)
    finally:
        # The request would otherwise refer to itself and stay in memory for longer.
        del vars(request)["multipart"]
