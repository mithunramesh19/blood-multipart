from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from blood_ingest import Index
from pipeline.cache import lookup

DOCS = ("🚀 Rocket rises", "Library")


def read(folder):
    index, built, key = lookup(folder, DOCS, "python")
    with index:
        return built, key, index.search("rocket")


def interrupt(folder):
    def crash(index, path):
        Path(path).write_bytes(b"incomplete")
        os._exit(7)
    with patch.object(Index, "save", crash):
        read(folder)


class CacheTests(unittest.TestCase):
    def test_reopen_while_old_reader_survives(self):
        with TemporaryDirectory() as folder:
            old, built, key = lookup(folder, DOCS, "blood")
            with old:
                self.assertTrue(built)
                warm, built, same = lookup(folder, list(DOCS), "blood")
                with warm:
                    self.assertFalse(built)
                    self.assertEqual((same, warm.rows), (key, old.rows))
                changed, built, other = lookup(folder, ["planets", "Library"], "blood")
                with changed:
                    self.assertTrue(built)
                    self.assertNotEqual(key, other)
                    self.assertEqual(changed.search("rocket"), [])
                self.assertEqual(old.search("rocket"), [(0, 0, DOCS[0])])
                self.assertNotEqual(key, read(folder)[1])

    def test_interrupted_writer_releases_lock(self):
        with TemporaryDirectory() as folder:
            process = get_context("spawn").Process(target=interrupt, args=(folder,))
            process.start()
            process.join(timeout=20)
            self.assertEqual(process.exitcode, 7)
            self.assertEqual(list(Path(folder).glob("*.sqlite")), [])
            self.assertTrue(read(folder)[0])
            self.assertFalse(read(folder)[0])

    def test_racing_readers(self):
        with TemporaryDirectory() as folder:
            with ProcessPoolExecutor(4, mp_context=get_context("spawn")) as pool:
                observations = list(pool.map(read, [folder] * 8))
            self.assertEqual(sum(row[0] for row in observations), 1)
            self.assertEqual(len({row[1] for row in observations}), 1)
            self.assertTrue(all(row[2] == [(0, 0, DOCS[0])] for row in observations))

    def test_input_identity(self):
        with TemporaryDirectory() as folder:
            keys = set()
            for docs in (["a", "bc"], ["ab", "c"], ["bc", "a"], ["a", "bc", ""]):
                index, _, key = lookup(folder, docs, "python")
                index.close()
                keys.add(key)
            self.assertEqual(len(keys), 4)
            with self.assertRaises(TypeError):
                lookup(folder, "raw string", "python")
            with self.assertRaises(ValueError):
                lookup(folder, DOCS, "other")
