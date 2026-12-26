"""Experimental callback adapter for Starlette's multipart reader."""

import ctypes as c
from pathlib import Path
from weakref import finalize

from python_multipart.exceptions import MultipartParseError

_lib = c.CDLL(str(Path(__file__).with_name("libmultipart.so")))
_lib.mp_new.argtypes = [c.c_char_p, c.c_size_t]
_lib.mp_close.argtypes = [c.c_uint64]
_lib.mp_batch.argtypes = [c.c_uint64, c.c_char_p, c.c_size_t, c.c_uint64,
                         c.POINTER(c.c_uint64), c.c_size_t]
_lib.mp_new.restype = _lib.mp_close.restype = _lib.mp_batch.restype = c.c_uint64
_lib.blood_last_trap_code.argtypes = []
_lib.blood_last_trap_code.restype = c.c_int32

# Keep in sync with bridge.blood. Zero signals a handle or runtime error.
_MORE, _SKIP, _BEGIN, _HEADER, _HEADERS, _DATA, _NEXT, _CLOSE, _EMPTY, _INVALID = range(1, 11)


def _checked(result):
    if not result:
        raise RuntimeError(f"Blood handle failed (trap {_lib.blood_last_trap_code()})")
    return result


_Events = c.c_uint64 * (4 * 32)


class MultipartParser:
    """One request per instance. Calls must be sequential."""

    def __init__(self, boundary, callbacks):
        if isinstance(boundary, str):
            boundary = boundary.encode("latin-1")
        if type(boundary) is not bytes:
            raise TypeError("boundary must be bytes or str")
        if not 1 <= len(boundary) <= 256 or b"\r" in boundary or b"\n" in boundary:
            raise MultipartParseError("Invalid boundary")
        self._id = _checked(_lib.mp_new(boundary, len(boundary)))
        # On cancellation a framework may drop the parser without finalizing.
        self._release = finalize(self, _lib.mp_close, self._id)
        self._callbacks = callbacks
        self._tail = b""
        self._done = self._busy = False
        self._events = _Events()

    def _emit(self, name, *args):
        callback = self._callbacks.get(name)
        if callback:
            callback(*args)

    def _require_open(self):
        if self._busy or not self._release.alive:
            raise ValueError("Parser is busy or closed")

    def write(self, data):
        self._require_open()
        self._busy = True
        try:
            if type(data) is not bytes:
                raise TypeError("Expected a bytes chunk")
            self._consume(self._tail + data)
            return len(data)
        except BaseException:
            self._busy = False
            self.close()
            raise
        finally:
            self._busy = False

    def _consume(self, buf):
        # Pass the original bytes plus an offset. Slicing the unread suffix
        # at each event would repeatedly copy a large chunk with many parts.
        pos = 0
        events = self._events
        while pos < len(buf):
            words = _checked(_lib.mp_batch(self._id, buf, len(buf), pos, events, len(events)))
            for i in range(0, words, 4):
                event = events[i]
                if event == _MORE:
                    self._tail = buf[pos:]
                    return
                if event == _INVALID:
                    raise MultipartParseError("Invalid multipart input")
                end = events[i + 1]
                if not pos < end <= len(buf):
                    raise RuntimeError("Blood returned an invalid consumed length")
                if event == _HEADER:
                    colon, value = events[i + 2], events[i + 3]
                    self._emit("on_header_field", buf, pos, pos + colon)
                    self._emit("on_header_value", buf, pos + value, end - 2)
                    self._emit("on_header_end")
                elif event == _HEADERS:
                    self._emit("on_headers_finished")
                elif event == _DATA:
                    self._emit("on_part_data", buf, pos, end)
                elif event != _SKIP:
                    if event in (_NEXT, _CLOSE):
                        self._emit("on_part_end")
                    if event in (_BEGIN, _NEXT):
                        self._emit("on_part_begin")
                    elif event in (_EMPTY, _CLOSE):
                        self._done = True
                        self._emit("on_end")
                    else:
                        raise RuntimeError("Unknown Blood event")
                pos = end
        self._tail = b""

    def finalize(self):
        self._require_open()
        self.close()
        if not self._done:
            raise MultipartParseError("Missing closing boundary")

    def close(self):
        if self._busy:
            raise ValueError("Parser is busy")
        if self._release.alive:
            _checked(self._release())
        self._tail = b""
        self._callbacks = {}
