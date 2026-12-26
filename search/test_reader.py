import unittest

from search.reader import Reader


class ReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = Reader()

    def test_best_of_three_preserves_absolute_unicode_offset(self):
        passage = "雪 café. The capital of France is Paris."
        hits = [("a", 0, "Red and blue are colors."), ("b", 91, passage),
                ("c", 0, "Summer is warm.")]
        answer = self.reader.answer("What is the capital of France?", hits)
        self.assertEqual(answer, ("b", 91 + passage.index("Paris"), "Paris"))

    def test_no_context_in_top_three(self):
        self.assertIsNone(self.reader.answer("Where?", []))
        hits = [("a", 0, "  ")] * 3 + [("b", 2, "Paris")]
        self.assertIsNone(self.reader.answer("Where?", hits))

    def test_answer_after_first_window(self):
        text = "Snow is cold. " * 140 + "The capital of France is Paris."
        answer = self.reader.answer("What is the capital of France?", [("a", 6, text)])
        self.assertEqual(answer, ("a", 6 + text.index("Paris"), "Paris"))

    def test_question_leaves_room_for_context(self):
        with self.assertRaises(ValueError):
            self.reader.answer("Where " * 450, [("a", 0, "Paris " * 200)])
