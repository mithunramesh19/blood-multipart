"""Passage offsets refer to decoded text, independent of multipart reads."""
import re
from itertools import batched


def passages(text, words=128):
    """Yield half-open character spans, preserving internal whitespace."""
    for group in batched(re.finditer(r"\S+", text), words):
        yield group[0].start(), group[-1].end()
