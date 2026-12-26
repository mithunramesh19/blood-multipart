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

    def test_saved_vector_rankings_match_original_index(self):
        import json
        root = Path(__file__).parent
        original = list(map(json.loads, (root / "quality.jsonl").read_text().splitlines()))
        rows = list(map(json.loads, (root / "lexical.jsonl").read_text().splitlines()))
        self.assertEqual(len(rows), 54)
        for ref, row in zip(original, rows[::3], strict=True):
            self.assertEqual(row["method"], "vector")
            self.assertEqual(row["question"], ref["question"])
            self.assertEqual(row["hits"][0], [ref["source"], ref["offset"]])
            self.assertEqual(row["evidence_rank"] == 1, ref["evidence"])
