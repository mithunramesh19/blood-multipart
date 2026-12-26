import unittest

from search.benchmark import fixture
from search.burst import burst
from search.embeddings import load_model


class BurstTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = load_model()
        cls.body, cls.docs = fixture()

    def test_bounded_workers_cover_every_request(self):
        row = burst(self.model, self.body, self.docs, 2, requests=3)
        self.assertEqual(len(row["requests"]), 3)
        for item in row["requests"]:
            self.assertLess(item["wait_ms"], item["private_ms"])
            self.assertLess(item["private_ms"], item["validated_ms"])
            self.assertLessEqual(item["validated_ms"], row["elapsed_ms"])

    def test_invalid_batch_fails(self):
        with self.assertRaises(ValueError):
            burst(self.model, self.body[:-8], self.docs, 2, requests=2)
