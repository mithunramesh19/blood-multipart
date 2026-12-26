import unittest

from search.embeddings import load_model
from search.index import Index


class IndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = load_model()

    def test_return_source_across_documents(self):
        index = Index(self.model)
        self.assertIsNone(index.search("kittens"))
        index.add("manual", "motor vehicle pressure " * 100)
        index.add("pets", "rain " * 128 + "cats and kittens")
        self.assertEqual(index.search("feline pets"), ("pets", 640, "cats and kittens"))
        self.assertEqual(index.search("vehicle pressure")[0], "manual")

    def test_failed_add_does_not_change_index(self):
        index = Index(self.model)
        index.add("a", "original passage")
        with self.assertRaises(ValueError):
            index.add("b", "  ")
        self.assertEqual(index.search("original"), ("a", 0, "original passage"))
