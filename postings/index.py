"""Exact, unranked postings for dense integer term IDs."""
from array import array
import ctypes as c
from pathlib import Path
import re


def encode(passages):
    vocabulary = {}
    pairs = array("Q")
    for i, text in enumerate(passages):
        for term in dict.fromkeys(re.findall(r"\w+", text.casefold())):
            pairs.extend((vocabulary.setdefault(term, len(vocabulary)), i))
    return vocabulary, pairs


def python_index(pairs, terms):
    result = [[] for _ in range(terms)]
    stream = iter(pairs)
    for token, passage in zip(stream, stream, strict=True):
        result[token].append(passage)
    return result


def native(profile):
    if profile not in ("release", "size"):
        raise ValueError("Unknown profile")
    invert = c.CDLL(str(Path(__file__).with_name(profile + ".so"))).invert
    invert.argtypes = [c.POINTER(c.c_uint64), c.c_size_t] * 3
    invert.restype = c.c_uint64

    def build(pairs, terms):
        if not isinstance(pairs, array) or pairs.typecode != "Q" or terms < 0:
            raise ValueError("Expected unsigned 64-bit pairs and a vocabulary size")
        offsets = (c.c_uint64 * (terms + 1))()
        ids = array("Q", [0]) * (len(pairs) // 2)
        if not invert((c.c_uint64 * len(pairs)).from_buffer(pairs), len(pairs),
                      offsets, len(offsets), (c.c_uint64 * len(ids)).from_buffer(ids), len(ids)):
            raise ValueError("Invalid token, passage order or incomplete pair")
        view = memoryview(ids)

        def lookup(term):
            if not 0 <= term < terms:
                raise IndexError(term)
            return view[offsets[term]:offsets[term + 1]]
        return lookup

    return build
