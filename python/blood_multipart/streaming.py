"""Hand an application each part of an upload while the rest is still arriving."""

import re

from ._native import CLOSE, DATA, HEADER, HEADERS_DONE, NEXT, MultipartError, NativeParser, as_bytes

# ; name="value" or ; name=value, where a quoted value may escape " and \
_PARAMETER = re.compile(r';\s*([^\s=;]+)\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^\s;]*))')
_ESCAPED = re.compile(r'\\(["\\])')


def _parameters(header):
    return {name.lower(): _ESCAPED.sub(r"\1", quoted) if quoted else plain
            for name, quoted, plain in _PARAMETER.findall(header)}


class Part:
    """One field or file. Iterate over it with `async for` to get its bytes.

    name and filename come from the client. Never use filename as a path.
    filename is None for an ordinary form field.
    """

    def __init__(self, headers, events):
        self.headers = headers
        disposition = _parameters(headers.get("content-disposition", ""))
        self.name = disposition.get("name")
        self.filename = disposition.get("filename")
        self.content_type = headers.get("content-type")
        self._events = events
        self._ended = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._ended:
            kind, value = await anext(self._events)
            if kind == DATA:
                return value
            self._ended = True
        raise StopAsyncIteration

    async def read(self, limit):
        """Return the whole part. Raise MultipartError if it is over limit bytes."""
        body = bytearray()
        async for chunk in self:
            body += chunk
            if len(body) > limit:
                raise MultipartError(f"Part {self.name!r} is larger than {limit} bytes")
        return bytes(body)


async def _events(parser, chunks):
    """Reduce the parser's events to headers, data and the end of each part."""
    headers, found = {}, []

    def handle(kind, data, start, end, colon, value):
        nonlocal headers
        if kind == DATA:
            found.append((DATA, data[start:end]))
        elif kind == HEADER:
            name = data[start:colon].decode("ascii").lower()
            # As in Starlette, the last of a repeated header wins.
            headers[name] = data[value:end - 2].decode("utf-8", "replace")
        elif kind == HEADERS_DONE:
            found.append((HEADERS_DONE, headers))
            headers = {}
        elif kind in (NEXT, CLOSE):
            found.append((CLOSE, None))

    async for chunk in chunks:
        parser.feed(as_bytes(chunk), handle)
        for event in found:
            yield event
        found.clear()
    parser.finish()


async def read_parts(content_type, chunks, *, max_header_count=8, max_header_size=4224):
    """Yield each Part of an upload in order.

    content_type is the request's Content-Type header, and chunks any async iterable of
    bytes, such as Starlette's request.stream(). Nothing is read ahead: the next
    chunk is requested only when the application asks for more. Asking for the next
    part skips whatever is left of the current one.

    Raises MultipartError if the upload is malformed or cut short. A cut-off upload
    can only be noticed at its end, so keep results provisional until the loop
    finishes, and discard them if it raises.
    """
    boundary = _parameters(content_type).get("boundary")
    if not content_type.lower().startswith("multipart/") or not boundary:
        raise MultipartError("Expected a multipart Content-Type with a boundary")
    parser = NativeParser(boundary, max_header_count, max_header_size)
    events = _events(parser, chunks)
    try:
        async for kind, value in events:
            if kind == HEADERS_DONE:
                part = Part(value, events)
                yield part
                async for _ in part:
                    pass
        if not parser.closed:
            raise MultipartError("The upload was not read to its end")
    finally:
        await events.aclose()
        parser.close()
