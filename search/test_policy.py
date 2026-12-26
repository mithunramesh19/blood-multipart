from contextlib import closing
import unittest

from search.heldout import split
from search.policy import Snapshot


class SnapshotTests(unittest.TestCase):
    def test_edits_and_failed_rebuild(self):
        with closing(Snapshot(split)) as index:
            for docs, rebuilt, hits in [
                (["old", "new"], True, [(0, 0, "old")]),
                (["old", "new"], False, [(0, 0, "old")]),
                (["other", "new"], True, []),
                (["other", "new"], False, []),
                (["new", "old"], True, [(1, 0, "old")]),
                ([], True, []),
            ]:
                self.assertEqual(index.update(docs), rebuilt)
                with self.assertRaises(TypeError):
                    index.update([None])
                self.assertFalse(index.update(docs))
                self.assertEqual(index.query("old"), hits)

    def test_split_failure_preserves_previous_snapshot(self):
        def flaky(text, *args):
            if text == "broken":
                raise RuntimeError("split failed")
            return split(text, *args)

        with closing(Snapshot(flaky)) as index:
            index.update(["old"])
            with self.assertRaisesRegex(RuntimeError, "split failed"):
                index.update(["new", "broken"])
            self.assertEqual(index.query("old"), [(0, 0, "old")])
            self.assertFalse(index.update(["old"]))
