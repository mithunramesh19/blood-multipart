import unittest

import numpy as np

from search.embeddings import embed, load_model


class EmbeddingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = load_model()

    def test_related_passage_scores_higher(self):
        vectors = embed(self.model, ["feline pets", "cats and kittens", "engine oil pressure"])
        self.assertEqual(vectors.shape, (3, 256))
        np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
        query, cats, engine = vectors
        self.assertGreater(query @ cats, query @ engine)

    def test_blank_query_is_invalid(self):
        with self.assertRaises(ValueError):
            embed(self.model, [" "])
