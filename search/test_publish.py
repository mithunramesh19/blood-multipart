import unittest

from search.publish import PARSERS, batch, connections, replace, search


class PublishTests(unittest.TestCase):
    def test_visibility_and_rollback(self):
        for parser in PARSERS.values():
            with connections("sqlite") as (writer, reader):
                first, rest = batch("orbit", 128)
                replace(writer, parser, [first, rest])
                self.assertEqual(search(reader, "orbit"), [0, 1])
                first, rest = batch("comet", 128)

                def disconnect():
                    yield first
                    self.assertEqual(search(writer, "comet"), [0])
                    self.assertEqual(search(reader, "comet"), [])
                    self.assertEqual(search(reader, "orbit"), [0, 1])
                    raise ConnectionError("disconnect")

                with self.assertRaises(ConnectionError):
                    replace(writer, parser, disconnect())
                self.assertEqual(search(reader, "orbit"), [0, 1])
                for _ in range(2):
                    replace(writer, parser, [first, rest])
                    self.assertEqual(search(reader, "orbit"), [])
                    self.assertEqual(search(reader, "comet"), [0, 1])

    def test_error_after_closing_boundary_still_rolls_back(self):
        for parser in PARSERS.values():
            with connections("sqlite") as (writer, reader):
                replace(writer, parser, batch("orbit", 128))

                def fail_late():
                    yield from batch("comet", 128)
                    self.assertEqual(search(writer, "comet"), [0, 1])
                    self.assertEqual(search(reader, "orbit"), [0, 1])
                    raise ConnectionError("failed after on_end")

                with self.assertRaises(ConnectionError):
                    replace(writer, parser, fail_late())
                self.assertEqual(search(reader, "orbit"), [0, 1])
                self.assertEqual(search(reader, "comet"), [])
