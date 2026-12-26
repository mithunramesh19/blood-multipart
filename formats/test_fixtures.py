"""Open the generated corpus and check the encoded bytes independently of HTTP."""
import csv
import json
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
from docx import Document
from PIL import Image
from pptx import Presentation
from pypdf import PdfReader

from formats.fixtures import generate


class Corpus(unittest.TestCase):
    def test_readers_and_sizes(self):
        with TemporaryDirectory() as folder:
            generate(folder)
            for size in (256, 2048):
                root = Path(folder) / str(size)
                files = list(root.iterdir())
                self.assertEqual(len(files), 8)
                for path in files:
                    with self.subTest(path=path):
                        self.assertAlmostEqual(path.stat().st_size / (size * 1024), 1, delta=.05)
                self.assertEqual(json.loads((root / "sample.json").read_bytes())[0]["id"], 0)
                with (root / "sample.csv").open() as f:
                    self.assertEqual(next(csv.DictReader(f))["id"], "0")
                table = duckdb.read_parquet(str(root / "sample.parquet"))
                self.assertGreater(table.fetchall()[-1][0], 100)
                for ext, kind in [("png", "PNG"), ("jpg", "JPEG")]:
                    with Image.open(root / f"sample.{ext}") as image:
                        image.load()
                        self.assertEqual(image.format, kind)
                self.assertEqual(len(Document(root / "sample.docx").inline_shapes), 1)
                self.assertEqual(len(Presentation(root / "sample.pptx").slides[0].shapes), 1)
                self.assertEqual(len(PdfReader(root / "sample.pdf").pages[0].images), 1)

    def test_repeatable_bytes(self):
        with TemporaryDirectory() as folder:
            generate(folder)
            hashes = {path: sha256(path.read_bytes()).digest() for path in Path(folder).glob("*/*")}
            generate(folder)
            for path, expected in hashes.items():
                with self.subTest(path=path):
                    self.assertEqual(sha256(path.read_bytes()).digest(), expected)
