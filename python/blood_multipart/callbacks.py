"""A parser class with the same callbacks as python_multipart.MultipartParser."""

from ._native import (BEGIN, CLOSE, DATA, EMPTY, HEADER, HEADERS_DONE, INVALID, NEXT, NativeParser,
                      as_bytes, problem)

_NAMES = ("on_part_begin", "on_header_begin", "on_header_field", "on_header_value", "on_header_end",
          "on_headers_finished", "on_part_data", "on_part_end", "on_end")


def _ignore(*_):
    pass


class MultipartParser:
    """Call write() with each chunk in order, then finalize().

    Two things differ from python-multipart. finalize() raises if the closing
    boundary never arrived, and any error closes the parser. Discard whatever the
    callbacks delivered when either method raises.
    """

    def __init__(self, boundary, callbacks=None, *, max_header_count=8, max_header_size=4224):
        self._parser = NativeParser(boundary, max_header_count, max_header_size)
        callbacks = callbacks or {}
        self._callbacks = [callbacks.get(name) or _ignore for name in _NAMES]
        self._busy = False

    def _require_ready(self):
        if self._busy:
            raise ValueError("A callback cannot call its own parser")
        if self._parser.closed:
            raise ValueError("The parser is closed")

    def write(self, data):
        """Parse one chunk and return its length."""
        self._require_ready()
        data = as_bytes(data)
        self._busy = True
        try:
            self._parse(data)
        except BaseException:
            self._parser.close()
            raise
        finally:
            self._busy = False
        return len(data)

    def _parse(self, chunk):
        # This runs for every network read and every small file, so it is one plain loop.
        (part_begin, header_begin, header_field, header_value, header_end,
         headers_finished, part_data, part_end, on_end) = self._callbacks
        parser = self._parser
        parser.add(chunk)
        data = parser.data
        while parser.unread:
            events = parser.events()
            start = parser.position
            for kind, end, a, b in events:
                if kind == DATA:
                    part_data(data, start, end)
                elif kind == HEADER:
                    header_begin()
                    header_field(data, start, start + a)
                    if start + b < end - 2:
                        header_value(data, start + b, end - 2)
                    header_end()
                elif kind == HEADERS_DONE:
                    headers_finished()
                elif kind == NEXT:
                    part_end()
                    part_begin()
                elif kind == BEGIN:
                    part_begin()
                elif kind == CLOSE:
                    part_end()
                    on_end()
                elif kind == EMPTY:
                    on_end()
                elif kind == INVALID:
                    raise problem(a)
                start = end

    def finalize(self):
        """Finish the upload. Raise MultipartError if it was cut short."""
        self._require_ready()
        self._parser.finish()

    def close(self):
        """Give up on the upload. Safe to call more than once."""
        if self._busy:
            raise ValueError("A callback cannot call its own parser")
        self._parser.close()
