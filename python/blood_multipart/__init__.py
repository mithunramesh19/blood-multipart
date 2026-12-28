"""Read multipart/form-data uploads while they arrive, with a parser written in Blood."""

from ._native import MultipartError
from .callbacks import MultipartParser
from .streaming import Part, read_parts

__all__ = ["MultipartError", "MultipartParser", "Part", "read_parts"]
__version__ = "0.1.0"
