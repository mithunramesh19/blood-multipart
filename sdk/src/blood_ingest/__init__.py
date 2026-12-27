"""Offline ingestion primitives for CPython on Linux x86-64."""
from contextlib import closing
from importlib import import_module
from pathlib import Path
import sqlite3

__all__ = ["Index", "SnapshotStore", "parser", "split"]


def _module(name):
    # The wheel vendors the repository modules under our own package name.
    prefix = __name__ + "." if Path(__file__).with_name("search").is_dir() else ""
    return import_module(prefix + name)


def _engine(name):
    if name not in ("python", "blood"):
        raise ValueError("Expected python or blood")
    return name


def parser(engine="blood"):
    """Return the callback parser class, one instance per request."""
    if _engine(engine) == "python":
        from python_multipart import MultipartParser
        return MultipartParser
    return _module("native").MultipartParser


def split(text, *, engine="blood", words=128, overlap=32, headings=True):
    """Yield character offsets into text using the same settings across engines."""
    module = "search.heldout" if _engine(engine) == "python" else "search.blood_split"
    return _module(module).split(text, words, overlap, headings)


class Index:
    """One immutable collection. Use as a context manager or call close()."""
    def __init__(self, docs, *, splitter="blood", postings=None, encoder="python", ranker="sqlite"):
        if isinstance(docs, (str, bytes)):
            raise TypeError("Expected a collection of documents")
        _engine(splitter)
        _engine(encoder)
        if ranker != "sqlite":
            _engine(ranker)
        if postings is not None:
            _engine(postings)
        elif encoder != "python":
            raise ValueError("Select a postings engine before selecting an encoder")
        rows = [(i, a, text[a:b]) for i, text in enumerate(docs)
                for a, b in split(text, engine=splitter)]
        self._lookup = None
        if postings:
            kernel = _module("postings.index")
            encode = kernel.encode if encoder == "python" else _module("postings.encoder").encode
            self._vocab, pairs = encode(text for _, _, text in rows)
            if postings == "python":
                self._lookup = kernel.python_index(pairs, len(self._vocab)).__getitem__
            else:
                self._lookup = kernel.native("release")(pairs, len(self._vocab))
        self._db = _module("search.fts").open_fts()
        self._ranker = ranker
        try:
            self._db.executemany("INSERT INTO docs VALUES (?, ?, ?)", rows)
            self._db.commit()
            if ranker != "sqlite":
                self._custom = _module("postings.bm25").Ranker(self._db)
        except BaseException:
            self.close()
            raise

    def _ensure_open(self):
        if self._db is None:
            raise ValueError("Index is closed")

    @property
    def rows(self):
        """Materialize (document number, character offset, text) in passage order."""
        self._ensure_open()
        return self._db.execute("SELECT path,start,body FROM docs ORDER BY rowid").fetchall()

    def search(self, question, limit=3):
        """Return ranked (document number, character offset, text) tuples."""
        self._ensure_open()
        if type(limit) is not int or limit < 1:
            raise ValueError("Expected a positive integer limit")
        if self._ranker != "sqlite":
            if limit != 3:
                raise ValueError("Experimental rankers support only top three")
            return self._custom.retrieve(question, engine=self._ranker)
        return _module("search.fts").retrieve(self._db, question, limit)

    def lookup(self, term):
        """Return zero-based passage IDs for one exact case-folded term."""
        self._ensure_open()
        if self._lookup is None:
            raise ValueError("This index has no exact postings")
        token = self._vocab.get(term.casefold())
        return [] if token is None else list(self._lookup(token))

    def save(self, path):
        """Write just the searchable FTS5 collection to a new private file."""
        self._ensure_open()
        path = Path(path).absolute()
        path.touch(mode=0o600, exist_ok=False)
        try:
            with closing(sqlite3.connect(path)) as destination:
                self._db.backup(destination)
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    @classmethod
    def open(cls, path):
        """Reopen a trusted SQLite snapshot read-only, without exact postings."""
        obj = cls.__new__(cls)
        obj._lookup = None
        obj._ranker = "sqlite"
        obj._db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        return obj

    def close(self):
        if self._db is not None:
            self._db.close()
            self._db = self._lookup = self._custom = self._vocab = None

    def __enter__(self):
        self._ensure_open()
        return self

    def __exit__(self, *exc):
        self.close()


from .store import SnapshotStore
