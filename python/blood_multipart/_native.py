"""Keep track of one upload: which bytes were read, and which wait for the next chunk.

The module _blood is native/python.c over native/bridge.blood. _ctypes_bridge does the
same without C, more slowly. Blood never keeps a pointer to Python's memory: it
borrows the bytes for one call.
"""

import os
from weakref import finalize

try:
    if os.environ.get("BLOOD_MULTIPART_BRIDGE") == "ctypes":
        from . import _ctypes_bridge as _blood
    else:
        from . import _blood
except (ImportError, OSError) as error:
    raise ImportError(f"Cannot load the Blood parser ({error}). The package supports Linux x86-64 "
                      "only, and a source checkout needs python/build.sh first.") from error

try:
    # Frameworks already turn python-multipart's error into a 400 response.
    from python_multipart.exceptions import MultipartParseError as _Base
except ImportError:
    _Base = ValueError


class MultipartError(_Base):
    """The upload is malformed, incomplete or over a limit. Discard all of it."""


# Keep these numbers in step with native/bridge.blood.
MORE, SKIP, BEGIN, HEADER, HEADERS_DONE, DATA, NEXT, CLOSE, EMPTY, INVALID = range(1, 11)
_PROBLEMS = {
    1: "Expected a boundary",
    2: "Malformed header",
    3: "Header line is too long",
    4: "Too many headers in one part",
}

BEGINS, ENDS, NOT_PLAIN, NEEDS_MORE, REFUSED = 1, 2, 4, 8, 16


def problem(code):
    return MultipartError(_PROBLEMS[code])


def as_bytes(data):
    """Accept anything bytes-like. A plain bytes object is passed on without a copy."""
    if type(data) is bytes:
        return data
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError(f"Expected bytes, not {type(data).__name__}")
    return bytes(data)


class NativeParser:
    """One upload. Add each chunk, then read events() or pieces() while `unread` is true.
    Call finish() at the end. Use one of the two kinds for a whole upload.
    """

    def __init__(self, boundary, max_header_count, max_header_size):
        if isinstance(boundary, str):
            boundary = boundary.encode("latin-1")
        boundary = as_bytes(boundary)
        if not 1 <= len(boundary) <= 256 or b"\r" in boundary or b"\n" in boundary:
            raise MultipartError("The boundary must be 1 to 256 bytes without line breaks")
        self._id = _blood.new(boundary, max_header_count, max_header_size)
        # Also frees the parser if a cancelled request simply drops this object.
        self._free = finalize(self, _blood.close, self._id)
        self._held = b""
        self._start = self.position = 0
        self.unread = False
        self._problem = None
        self.closed = False
        # The chunk being read. Empty once it has no unread bytes.
        self.data = b""

    def add(self, chunk):
        """Give the parser the next chunk. Everything before it must have been read."""
        # Bytes that were undecided last time go in front, usually a few or none.
        if self._held:
            chunk = self._held + chunk
            self._held = b""
        self.data = chunk
        self._start = 0
        self.unread = len(chunk) > 0

    def events(self):
        """Return the next (kind, end, a, b) records, at least one.

        Each event starts where the one before it ended, the first at `position`. For a
        header, a and b are the lengths up to the colon and the start of the value.
        """
        self.position = self._start
        records = _blood.events(self._id, self.data, self._start)
        kind, end, _, _ = records[-1]
        self._advance(end, kind == MORE)
        return records

    def pieces(self):
        """Return the next piece records, at least one.

        A piece is (flags, end, body, header lines, name, filename, content type). All but
        the first three are None unless a part begins.
        """
        if self._problem:
            raise self._problem
        records = _blood.pieces(self._id, self.data, self._start)
        last = records[-1]
        if last[0] & REFUSED:
            # Hand over what came before the problem first. The next call raises.
            self._problem = problem(last[2])
            records.pop()
            if not records:
                raise self._problem
        else:
            self._advance(last[1], last[0] & NEEDS_MORE)
        return records

    def _advance(self, end, needs_more):
        """Continue from end, or hold back the undecided bytes after it for the next chunk."""
        if not needs_more and end < len(self.data):
            self._start = end
            return
        self._held = self.data[end:]
        self.unread = False
        # Let go of the chunk now. Kept until the next one, it would cost every waiting
        # upload its memory, and the server a fresh buffer for every read.
        self.data = b""

    def finish(self):
        """Release the parser. Raise if the upload never reached its closing boundary."""
        complete = not self.closed and _blood.finished(self._id)
        self.close()
        if not complete:
            raise MultipartError("The upload ended before its closing boundary")

    def close(self):
        self._free()
        self.closed = True
        self.data = self._held = b""
        self.unread = False
