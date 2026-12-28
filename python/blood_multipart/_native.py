"""Load the Blood library and turn its event records into Python tuples.

native/bridge.blood is the other side of this file. Blood never keeps a pointer
to Python's memory: it borrows the bytes for one call and returns positions in them.
"""

import ctypes as c
from pathlib import Path
from weakref import finalize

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

_WORDS = 4  # per event: kind, end position and two details
_BATCH = 32 * _WORDS
_Batch = c.c_uint64 * _BATCH

_path = Path(__file__).with_name("libmultipart.so")
try:
    _lib = c.CDLL(str(_path))
except OSError as error:
    raise ImportError(f"Cannot load {_path.name}. The package supports Linux x86-64 only, "
                      "and a source checkout needs python/build.sh first.") from error
_lib.mp_new.argtypes = [c.c_char_p, c.c_size_t, c.c_uint64, c.c_uint64]
_lib.mp_close.argtypes = [c.c_uint64]
_lib.mp_batch.argtypes = [c.c_uint64, c.c_char_p, c.c_size_t, c.c_uint64,
                          c.POINTER(c.c_uint64), c.c_size_t]
_lib.mp_new.restype = _lib.mp_close.restype = _lib.mp_batch.restype = c.c_uint64
_lib.blood_last_trap_code.argtypes = []
_lib.blood_last_trap_code.restype = c.c_int32


def _checked(result):
    if not result:
        raise RuntimeError(f"The Blood parser failed (trap {_lib.blood_last_trap_code()})")
    return result


def as_bytes(data):
    """Accept anything bytes-like. A plain bytes object is passed on without a copy."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError(f"Expected bytes, not {type(data).__name__}")
    return bytes(data)


class NativeParser:
    """One upload. Feed it chunks in order, then call finish()."""

    def __init__(self, boundary, max_header_count, max_header_size):
        if isinstance(boundary, str):
            boundary = boundary.encode("latin-1")
        boundary = as_bytes(boundary)
        if not 1 <= len(boundary) <= 256 or b"\r" in boundary or b"\n" in boundary:
            raise MultipartError("The boundary must be 1 to 256 bytes without line breaks")
        self._id = _checked(_lib.mp_new(boundary, len(boundary), max_header_count, max_header_size))
        # Also frees the parser if a cancelled request simply drops this object.
        self._free = finalize(self, _lib.mp_close, self._id)
        self._unread = b""
        self._batch = _Batch()
        self._complete = False
        self.closed = False

    def feed(self, chunk, handle):
        """Call handle(kind, data, start, end, a, b) for each event in this chunk.

        The event covers data[start:end]. For a header, a is the position of
        the colon and b the start of the value. This runs once per network read,
        so it is a plain loop: a generator made small reads measurably slower.
        """
        # Bytes that were undecided last time go in front, usually a few or none.
        data = self._unread + chunk if self._unread else chunk
        batch = self._batch
        size, start = len(data), 0
        while start < size:
            words = _checked(_lib.mp_batch(self._id, data, size, start, batch, _BATCH))
            for i in range(0, words, _WORDS):
                kind = batch[i]
                if kind == MORE:
                    self._unread = data[start:]
                    return
                if kind == INVALID:
                    raise MultipartError(_PROBLEMS[batch[i + 2]])
                end = batch[i + 1]
                if kind == HEADER:
                    handle(kind, data, start, end, start + batch[i + 2], start + batch[i + 3])
                elif kind != SKIP:
                    if kind == CLOSE or kind == EMPTY:
                        self._complete = True
                    handle(kind, data, start, end, 0, 0)
                start = end
        self._unread = b""

    def finish(self):
        """Release the parser. Raise if the upload never reached its closing boundary."""
        self.close()
        if not self._complete:
            raise MultipartError("The upload ended before its closing boundary")

    def close(self):
        self._free()
        self.closed = True
        self._unread = b""
