"""Optional Blood passage scanner. Build with sh search/build_split.sh."""
import ctypes as c
from pathlib import Path
import sys

from search.heldout import split as reference


_lib = c.CDLL(str(Path(__file__).with_name("libsplit.so")))
_scan = _lib.split_words
_scan.argtypes = [c.c_char_p, c.c_size_t, c.c_uint64, c.c_uint64, c.c_uint64,
                  c.POINTER(c.c_uint64), c.c_size_t]
_scan.restype = c.c_uint64


def split(text, words=128, overlap=0, headings=False):
    """Yield Python character spans. One saved start supports up to 50% overlap."""
    if (type(text) is not str or type(words) is not int or type(overlap) is not int
            or not 0 <= overlap < words <= sys.maxsize or overlap > words // 2):
        yield from reference(text, words, overlap, headings)
        return
    # Native-endian UTF-32 maps one Python character to one u32, including
    # non-BMP characters. Explicit lengths preserve embedded NULs.
    raw = text.encode("utf-32-le" if sys.byteorder == "little" else "utf-32-be", "surrogatepass")
    capacity = min(8192, max(32, 2 * (len(text) // (words - overlap) + 1)))
    while True:
        spans = (c.c_uint64 * capacity)()
        used = _scan(raw, len(text), words, overlap, bool(headings), spans, capacity)
        if not used:
            raise RuntimeError("Blood split_words failed")
        if used - 1 <= capacity:
            break
        capacity = used - 1
    for i in range(0, used - 1, 2):
        yield spans[i], spans[i + 1]
