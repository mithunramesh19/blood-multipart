import unittest

from search.benchmark import fixture, measure
from search.embeddings import load_model


class BenchmarkTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = load_model()

    async def test_first_hit_precedes_completion(self):
        body, docs = fixture()
        row = await measure(self.model, body, docs)
        self.assertEqual(row["first_bytes"], 5 * 65536)
        self.assertLess(row["first_bytes"], len(body))
        self.assertLess(row["part_ms"], row["private_ms"])
        self.assertLess(row["private_ms"], row["searchable_ms"])

    async def test_truncated_batch_never_returns_a_result(self):
        body, docs = fixture()
        with self.assertRaises(ValueError):
            await measure(self.model, body[:-8], docs)
