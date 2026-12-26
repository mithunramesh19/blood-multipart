from pathlib import Path
import unittest

from ci.replay import heads


class SnapshotTests(unittest.TestCase):
    def test_all_pull_requests_including_side_branch(self):
        commits = heads(Path("ci/heads.tsv").read_text())
        self.assertEqual(list(commits), [*range(1, 27), *range(28, 33)])
        self.assertTrue(commits[22].startswith("4d6432c"))

    def test_no_duplicate_or_symbolic_revisions(self):
        row = "1\t" + "a" * 40 + "\ttests/parity\n"
        for data in (row + row, row.replace("a" * 40, "main")):
            with self.assertRaises(ValueError):
                heads(data)

    def test_guide_covers_every_snapshot_once(self):
        from ci.replay import decisions
        commits = heads(Path("ci/heads.tsv").read_text())
        guide = decisions()
        self.assertEqual(list(guide), list(commits))
        for n, entry in guide.items():
            self.assertIn(f"/pull/{n})", entry)
            self.assertIn(commits[n][:7], entry)
