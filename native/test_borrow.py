import unittest

from native.borrow import FACTORIES, MODES, feed, fixture, verify


class BorrowTests(unittest.TestCase):
    def test_fragmented_views_survive_finalization(self):
        payload = b"abc\r\n--bX\xffdef"
        wire = b"--bench\r\nX: y\r\n\r\n" + payload + b"\r\n--bench--"
        for factory in FACTORIES.values():
            for size in (1, 7, 65536):
                with self.subTest(factory=factory, size=size):
                    views = []
                    reads = [wire[i:i + size] for i in range(0, len(wire), size)]
                    feed(factory, reads, "view", views.append)
                    if size > len(wire):
                        self.assertIs(views[0].obj, wire)
                    del reads
                    self.assertTrue(all(v.readonly for v in views))
                    self.assertEqual(b"".join(views), payload)
                    for view in views:
                        view.release()
                        with self.assertRaises(ValueError):
                            view.tobytes()

    def test_copy_ownership_and_match(self):
        for factory in FACTORIES.values():
            for parts in (1, 256):
                reads, expected = fixture(parts, 65536)
                sizes = {mode: verify(factory, reads, mode, expected) for mode in MODES}
                self.assertEqual(sizes["copy"], 2**21)
                self.assertEqual(sizes["view"], 0)
                self.assertGreater(sizes["slice"], 0)
                if parts == 1:
                    self.assertLess(sizes["slice"], sizes["copy"])

    def test_reject_wrong_digest_or_missing_trailer(self):
        reads, expected = fixture(1, 4096)
        for factory in FACTORIES.values():
            for mode in MODES:
                with self.assertRaises(ValueError):
                    verify(factory, [reads[0], *reversed(reads[1:-1]), reads[-1]], mode, expected)
                with self.assertRaises(ValueError):
                    verify(factory, reads[:-1], mode, expected)
