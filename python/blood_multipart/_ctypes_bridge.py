"""The same functions as native/python.c, without any C: ctypes calls Blood directly.

ctypes ships with Python and can call any compiled library. It is slower, because it
converts every argument on every call and the records become Python objects here.
Set BLOOD_MULTIPART_BRIDGE=ctypes to use it.
"""

import ctypes as c
from pathlib import Path
import struct

_EVENT, _PIECE = struct.Struct("4Q"), struct.Struct("12Q")
_BUFFER = c.c_uint64 * (32 * 12)
_BEGINS, _REFUSED = 1, 16

_lib = c.CDLL(str(Path(__file__).with_name("libmultipart.so")))
_lib.mp_new.argtypes = [c.c_char_p, c.c_size_t, c.c_uint64, c.c_uint64]
_lib.mp_close.argtypes = _lib.mp_finished.argtypes = [c.c_uint64]
_lib.mp_batch.argtypes = _lib.mp_pieces.argtypes = [
    c.c_uint64, c.c_char_p, c.c_size_t, c.c_uint64, c.POINTER(c.c_uint64), c.c_size_t]
for _name in ("mp_new", "mp_close", "mp_finished", "mp_batch", "mp_pieces"):
    getattr(_lib, _name).restype = c.c_uint64
_lib.blood_last_trap_code.argtypes = []
_lib.blood_last_trap_code.restype = c.c_int32


def _checked(result):
    if not result:
        raise RuntimeError(f"The Blood parser failed (trap {_lib.blood_last_trap_code()})")
    return result


def new(boundary, max_header_count, max_header_size):
    return _checked(_lib.mp_new(boundary, len(boundary), max_header_count, max_header_size))


def close(parser):
    return bool(_lib.mp_close(parser))


def finished(parser):
    return bool(_lib.mp_finished(parser))


def _records(function, record, parser, data, start):
    if start == len(data):
        return []
    # A buffer per call, because ctypes lets other threads run during the call.
    out = _BUFFER()
    words = _checked(function(parser, data, len(data), start, out, len(out)))
    return list(record.iter_unpack(memoryview(out)[:words]))


def events(parser, data, start):
    return _records(_lib.mp_batch, _EVENT, parser, data, start)


def pieces(parser, data, start):
    def text(at, end):
        return data[at:end].decode("utf-8", "replace") if at else None

    found = []
    for (flags, end, body, body_end, lines, lines_end, name, name_end, filename, filename_end,
         kind, kind_end) in _records(_lib.mp_pieces, _PIECE, parser, data, start):
        content = body if flags & _REFUSED else data[body:body_end]
        if flags & _BEGINS:
            found.append((flags, end, content, data[lines:lines_end], text(name, name_end),
                          text(filename, filename_end), text(kind, kind_end)))
        else:
            found.append((flags, end, content, None, None, None, None))
    return found
