import unittest

from search.reader import Reader


class WindowTests(unittest.TestCase):
    def test_context_offsets_and_late_window(self):
        reader = Reader()
        text = "雪 " + "Snow is cold. " * 140 + "The capital of France is Paris."
        hits = [(1, 19, text)]
        windows = list(reader.windows("What is the capital of France?", hits))
        self.assertGreater(len(windows), 1)
        self.assertEqual(windows[-1].best()[1], (1, 19 + text.index("Paris"), "Paris"))
        self.assertEqual(windows[0].offsets[0], (0, 1))

    def test_empty_passage_does_not_renumber_hits(self):
        windows = list(Reader().windows("Capital?", [(0, 0, ""), (1, 1, "Rome.")]))
        self.assertEqual([w.rank for w in windows], [2])

    def test_excludes_31st_token_and_prefers_first_equal_score(self):
        import numpy as np
        from search.reader import Window
        text = "a" * 30 + "b"
        window = Window(1, 0, 10, text, [(i, i+1) for i in range(31)],
                        np.array([5] + [0]*30), np.array([0]*29 + [1, 6]))
        self.assertEqual(window.best(), (6, (0, 10, "a" * 30)))
