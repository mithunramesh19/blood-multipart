from contextlib import closing
from pathlib import Path
import unittest

from search.lexical import build, retrieve


class LexicalTests(unittest.TestCase):
    def test_offsets_and_literal_query(self):
        with closing(build(128)) as db:
            self.assertEqual(retrieve(db, "?!"), [])
            hits = retrieve(db, '"fixtures" OR license?', limit=3)
            self.assertEqual(len(hits), 3)
            for path, start, text in hits:
                source = Path(path).read_text(encoding="utf8")
                self.assertEqual(source[start:start + len(text)], text)

    def test_fusion_rewards_agreement(self):
        from search.lexical import fuse
        self.assertEqual(fuse(["a", "c"], ["b", "c"]), ["c", "a", "b"])
