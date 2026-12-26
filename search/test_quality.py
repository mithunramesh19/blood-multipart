import unittest
from pathlib import Path

from search.quality import CASES, evaluate
from search.embeddings import load_model


class QualityTests(unittest.TestCase):
    def test_reference_evidence_is_present(self):
        for _, path, evidence in CASES:
            self.assertIn(evidence, Path(path).read_text(encoding="utf8"))

    def test_scanners_retrieve_identical_passages(self):
        from search.chunks import word_spans
        from unittest.mock import patch

        model = load_model()
        with patch("search.index.passages", word_spans):
            baseline = evaluate(model, 128)
        self.assertEqual(evaluate(model, 128), baseline)
