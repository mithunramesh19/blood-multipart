from pathlib import Path
import tempfile
import shutil
import sqlite3
from contextlib import closing
import unittest

from blood_ingest import Index, SnapshotStore, parser, split

DOCS = ["# Opening\n🚀 Rocket launch", "# Notes\nLibrary books run."]


class Contract(unittest.TestCase):
    def test_byte_and_character_offsets(self):
        for name in ("python", "blood"):
            parts = []
            parser_obj = parser(name)(b"x", {"on_part_data": lambda buf, a, b: parts.append(buf[a:b])})
            for piece in (b"--x\r\n\r\nhello\r", b"\n--x--\r\n"):
                parser_obj.write(piece)
            parser_obj.finalize()
            self.assertEqual(b"".join(parts), b"hello")
            self.assertEqual(list(split("🚀 foo bar", engine=name, words=2, overlap=0)), [(0, 5), (6, 9)])

    def test_crossed_controls(self):
        for splitter in ("python", "blood"):
            for postings in ("python", "blood"):
                with Index(DOCS, splitter=splitter, postings=postings) as index:
                    self.assertEqual(index.lookup("BOOKS"), [1])
                    self.assertEqual(index.lookup("book"), [])
                    self.assertEqual(index.search("book"), [(1, 0, DOCS[1])])
                    self.assertEqual(index.search("??"), [])

    def test_sqlite_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test?#.db"
            with Index(DOCS) as index:
                index.save(path)
            with Index.open(path) as index:
                self.assertEqual(index.search("rocket"), [(0, 0, DOCS[0])])
                self.assertEqual(index.rows[1], (1, 0, DOCS[1]))
                with self.assertRaises(ValueError):
                    index.lookup("book")

    def test_explicit_configuration(self):
        with self.assertRaises(ValueError):
            parser("invalid")
        with self.assertRaises(ValueError):
            Index(DOCS, postings="invalid")
        with self.assertRaises(TypeError):
            Index("one document")
        with Index([]) as index:
            self.assertEqual(index.search("rocket"), [])

    def test_separate_native_encoder_and_ranker(self):
        for encoder in ("blood", "python"):
            for ranker in ("blood", "python"):
                with Index(DOCS, postings="blood", encoder=encoder, ranker=ranker) as index:
                    self.assertEqual(index.lookup("rocket"), [0])
                    self.assertEqual(index.search("book"), [(1, 0, DOCS[1])])

    def test_refuse_existing_snapshot_and_closed_index(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "snapshot.db"
            with Index(DOCS) as original:
                original.save(path)
            with Index(["replacement"], postings="blood", ranker="blood") as replacement:
                with self.assertRaises(FileExistsError):
                    replacement.save(path)
            with Index.open(path) as reopened:
                self.assertEqual(reopened.search("rocket"), [(0, 0, DOCS[0])])
            for index in (original, replacement, reopened):
                index.close()
                with self.assertRaises(ValueError):
                    index.search("books")
                with self.assertRaises(ValueError):
                    index.lookup("rocket")
                with self.assertRaises(ValueError):
                    index.save(path)


class StoreContract(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = SnapshotStore(folder.name)

    def test_identity_and_reopen(self):
        for engine in ("python", "blood"):
            key, built = self.store.ensure(iter(DOCS), splitter=engine)
            self.assertRegex(key, r"^[0-9a-f]{64}$")
            self.assertTrue(built)
            self.assertEqual(self.store.ensure(DOCS, splitter=engine), (key, False))
            self.assertEqual(self.store.publish(DOCS, splitter=engine), key)
            with SnapshotStore(self.root).open(key) as index:
                self.assertEqual(index.rows, [(i, 0, text) for i, text in enumerate(DOCS)])
                self.assertEqual(self.store.search(key, "book", limit=1), [(1, 0, DOCS[1])])
                self.assertNotEqual(self.store.publish(reversed(DOCS), splitter=engine), key)
                self.assertEqual(index.search("rocket"), [(0, 0, DOCS[0])])

    def test_invalid_id_missing_or_wrong_snapshot(self):
        for value in (None, b"a"*64, "../snapshot", "a"*63, "a"*65, "A"*64, "g"*64, "a"*64+"\n"):
            with self.assertRaises(ValueError):
                self.store.open(value)
        other = "0"*64
        with self.assertRaises(FileNotFoundError):
            self.store.search(other, "rocket")
        key = self.store.publish(DOCS)
        path = self.root / f"{key}.sqlite"
        wrong = self.root / f"{other}.sqlite"
        shutil.copyfile(path, wrong)
        with self.assertRaises(ValueError):
            self.store.open(other)
        with closing(sqlite3.connect(path)) as db:
            db.execute("UPDATE snapshot SET version='old'")
            db.commit()
        with self.assertRaises(ValueError):
            self.store.ensure(DOCS)

    def test_bad_file_and_symlinks(self):
        key = self.store.publish(DOCS)
        path = self.root / f"{key}.sqlite"
        target = path.rename(self.root / "target")
        path.symlink_to(target)
        with self.assertRaises(ValueError):
            self.store.open(key)
        with self.assertRaises(ValueError):
            self.store.publish(DOCS)
        path.unlink()
        path.write_bytes(b"not a snapshot")
        with self.assertRaises(ValueError):
            self.store.search(key, "rocket")

    def test_wrong_schema_and_symlink_lock(self):
        key = self.store.publish(DOCS)
        path = self.root / f"{key}.sqlite"
        with closing(sqlite3.connect(path)) as db:
            db.execute("DROP TABLE docs")
            db.execute("CREATE TABLE docs(path, start, body, rank, docs)")
        with self.assertRaises(ValueError):
            self.store.open(key)
        path.unlink()
        lock = path.with_suffix(".lock")
        lock.unlink()
        lock.symlink_to(self.root / "target")
        with self.assertRaises(ValueError):
            self.store.publish(DOCS)
