"""Passage offsets refer to decoded text, independent of multipart reads."""
import re
from itertools import batched


def word_spans(text, words=128):
    """Yield half-open character spans, preserving internal whitespace."""
    for group in batched(re.finditer(r"\S+", text), words):
        yield group[0].start(), group[-1].end()


# Match a whole passage in C instead of allocating a Match per word.
_PASSAGE = re.compile(r"\S+(?:\s+\S+){0,127}")


def passages(text, words=128):
    if type(words) is not int or words != 128:
        yield from word_spans(text, words)
        return
    for match in _PASSAGE.finditer(text):
        yield match.span()
