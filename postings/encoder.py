"""Python Unicode semantics followed by native word scanning and ID assignment."""
from array import array
import ctypes as c
from functools import cache
from pathlib import Path
import re


@cache
def _kernel():
    scan = c.CDLL(str(Path(__file__).with_name("release.so"))).word_ids
    scan.argtypes = [c.c_char_p, c.c_size_t] + [c.POINTER(c.c_uint64), c.c_size_t] * 3
    scan.restype = c.c_uint64
    return scan


def encode(passages):
    """Match postings.index.encode, preserving first occurrence order."""
    text = "\0".join(s.replace("\0", " ") for s in passages).casefold()
    # Non-ASCII characters retained by this regex are exactly Python word
    # characters. In UTF-8 their bytes all have the high bit set.
    raw = re.sub(r"[^\w\x00-\x7f]", " ", text).encode("utf8")
    capacity = max(16, len(raw) // 32)
    length = max(32, len(raw) // 3 + 2)
    scan = _kernel()
    while True:
        slots = (c.c_uint64 * (2 * capacity))()
        words = (c.c_uint64 * (3 * capacity))()
        pairs = array("Q", [0]) * length
        status = scan(raw, len(raw), slots, len(slots), words, len(words),
                      (c.c_uint64 * length).from_buffer(pairs), length)
        if status == 3:
            break
        if status == 1:
            length *= 2
        elif status == 2:
            capacity *= 2
        else:
            raise RuntimeError("Blood word_ids failed")
    vocabulary = {raw[words[3*i]:words[3*i + 1]].decode("utf8"): i for i in range(pairs[0])}
    end = pairs[1]
    del pairs[end:]
    del pairs[:2]
    return vocabulary, pairs
