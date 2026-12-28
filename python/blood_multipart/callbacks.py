"""A parser class with the same callbacks as python_multipart.MultipartParser."""

from ._native import BEGIN, CLOSE, DATA, EMPTY, HEADER, HEADERS_DONE, NEXT, NativeParser, as_bytes


class MultipartParser:
    """Call write() with each chunk in order, then finalize().

    Two things differ from python-multipart. finalize() raises if the closing
    boundary never arrived, and any error closes the parser. Discard whatever the
    callbacks delivered when either method raises.
    """

    def __init__(self, boundary, callbacks=None, *, max_header_count=8, max_header_size=4224):
        self._parser = NativeParser(boundary, max_header_count, max_header_size)
        self._callbacks = {k: f for k, f in (callbacks or {}).items() if f}
        self._on_data = self._callbacks.get("on_part_data", lambda *_: None)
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
            self._parser.feed(data, self._handle)
        except BaseException:
            self._parser.close()
            raise
        finally:
            self._busy = False
        return len(data)

    def _handle(self, kind, data, start, end, colon, value):
        if kind == DATA:
            self._on_data(data, start, end)
        elif kind == HEADER:
            self._call("on_header_begin")
            self._call("on_header_field", data, start, colon)
            if value < end - 2:
                self._call("on_header_value", data, value, end - 2)
            self._call("on_header_end")
        elif kind == HEADERS_DONE:
            self._call("on_headers_finished")
        else:
            if kind == NEXT or kind == CLOSE:
                self._call("on_part_end")
            if kind == BEGIN or kind == NEXT:
                self._call("on_part_begin")
            if kind == CLOSE or kind == EMPTY:
                self._call("on_end")

    def _call(self, name, *args):
        if name in self._callbacks:
            self._callbacks[name](*args)

    def finalize(self):
        """Finish the upload. Raise MultipartError if it was cut short."""
        self._require_ready()
        self._parser.finish()

    def close(self):
        """Give up on the upload. Safe to call more than once."""
        if self._busy:
            raise ValueError("A callback cannot call its own parser")
        self._parser.close()
