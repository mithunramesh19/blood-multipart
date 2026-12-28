"""Hand an application each part of an upload while the rest is still arriving."""

import re
from asyncio import CancelledError

from ._native import BEGINS, ENDS, NOT_PLAIN, MultipartError, NativeParser, as_bytes

# ; name="value" or ; name=value, where a quoted value may escape " and \
# Some clients send "folder\" without escaping the last character. So \" also closes a
# value at the very end. Anywhere else it must stay an escaped quote: guessing there
# would let a file name change the field name.
_PARAMETER = re.compile(r"""
    ;\s*([^\s=;]+)\s*=\s*
    (?: "( (?:[^"\\]|\\.)* \\ (?="\s*$) | (?:[^"\\]|\\.)* )"
      | ([^\s;]*) )""", re.VERBOSE)
_ESCAPED = re.compile(r'\\(["\\])')


def _parameters(header):
    return {name.lower(): _ESCAPED.sub(r"\1", quoted) if quoted else plain
            for name, quoted, plain in _PARAMETER.findall(header)}


class Part:
    """One field or file. Iterate over it with `async for` to get its bytes.

    name and filename come from the client. Never use filename as a path.
    filename is None for an ordinary form field.
    """

    def __init__(self, upload, record):
        # The body bytes that came with the headers. A small file is usually all here.
        flags, _, self._first, self._lines, self.name, self.filename, self.content_type = record
        self._upload = upload
        self._headers = None
        self._ended = flags & ENDS
        if flags & NOT_PLAIN:
            disposition = _parameters(self.headers["content-disposition"])
            self.name = disposition.get("name")
            self.filename = disposition.get("filename")

    @property
    def headers(self):
        """Every header, with lower-case names. Built when first asked for."""
        if self._headers is None:
            self._headers = {}
            for line in self._lines.split(b"\r\n")[:-1]:
                name, _, value = line.partition(b":")
                # As in Starlette, the last of a repeated header wins.
                self._headers[name.decode("ascii").lower()] = value.lstrip(b" ").decode("utf-8", "replace")
        return self._headers

    def __aiter__(self):
        return self

    async def __anext__(self):
        if chunk := self._first:
            self._first = b""
            return chunk
        upload = self._upload
        while not self._ended:
            record = next(upload.records, None) or await upload.more()
            self._ended = record[0] & ENDS
            if chunk := record[2]:
                return chunk
        raise StopAsyncIteration

    async def read(self, limit):
        """Return the whole part. Raise MultipartError if it is over limit bytes."""
        body, self._first = self._first, b""
        size, chunks = len(body), [body]
        while size <= limit:
            if self._ended:
                # A small file is one chunk, which join returns without a copy.
                return b"".join(chunks)
            try:
                async for chunk in self:
                    size += len(chunk)
                    chunks.append(chunk)
                    break
            except CancelledError:
                self._upload.give_up()
                raise
        raise MultipartError(f"Part {self.name!r} is larger than {limit} bytes")


class _Upload:
    """The parser's pieces, reading another chunk only when they run out."""

    def __init__(self, parser, chunks):
        self._parser = parser
        self._chunks = aiter(chunks)
        self._failed = False
        self.records = iter(())

    def _require_open(self):
        if self._parser.closed:
            raise MultipartError("Read each part inside the read_parts loop")

    def give_up(self):
        """Refuse to go on, because bytes the application waited for were dropped."""
        self._failed = True

    async def more(self):
        """Return the next piece, or None at the end of a complete upload."""
        if self._failed:
            # The application caught an earlier error and carried on.
            raise MultipartError("The upload was not read to its end")
        self._require_open()
        self._failed = True
        parser = self._parser
        while not parser.unread:
            try:
                chunk = await anext(self._chunks)
            except StopAsyncIteration:
                parser.finish()
                return None
            except CancelledError:
                # A timeout, say. Nothing was read, so the application may try again.
                self._failed = False
                raise
            # The application may have left the loop during that wait.
            self._require_open()
            parser.add(as_bytes(chunk))
        self.records = iter(parser.pieces())
        self._failed = False
        return next(self.records)


async def read_parts(content_type, chunks, *, max_header_count=8, max_header_size=4224):
    """Yield each Part of an upload in order.

    content_type is the request's Content-Type header, and chunks any async iterable of
    bytes, such as Starlette's request.stream(). Nothing is read ahead: the next
    chunk is requested only when the application asks for more. Asking for the next
    part skips whatever is left of the current one.

    Raises MultipartError if the upload is malformed or cut short. A cut-off upload
    can only be noticed at its end, so keep results provisional until the loop
    finishes, and discard them if it raises.

    If a timeout cancels a wait for a part's next chunk, you can ask for it again, as long
    as the source of chunks allows that. An async generator, such as Starlette's
    request.stream(), ends when a wait for it is cancelled, which counts as a cut-off
    upload. So does cancelling part.read(). Cancelling the wait for the next part ends
    the loop for good.
    """
    boundary = _parameters(content_type).get("boundary")
    if not content_type.lower().startswith("multipart/") or not boundary:
        raise MultipartError("Expected a multipart Content-Type with a boundary")
    parser = NativeParser(boundary, max_header_count, max_header_size)
    try:
        upload = _Upload(parser, chunks)
        while record := next(upload.records, None) or await upload.more():
            if record[0] & BEGINS:
                part = Part(upload, record)
                record = None  # It holds the part's first bytes, which the part lets go of.
                yield part
                part._first = b""
                if not part._ended:
                    async for _ in part:
                        pass
    finally:
        parser.close()
