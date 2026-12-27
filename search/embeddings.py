"""Local static embeddings shared by both parser configurations."""
import os
from pathlib import Path

import numpy as np


def load_model():
    from model2vec import StaticModel

    return StaticModel.from_pretrained(Path(os.environ["POTION_DIR"]).resolve(strict=True))


def embed(model, texts):
    if not texts or any(not text.strip() for text in texts):
        raise ValueError("Expected nonempty text")
    vectors = model.encode(texts, normalize=True, max_length=None)
    if vectors.shape != (len(texts), 256) or not np.allclose(
        np.linalg.norm(vectors, axis=1), 1, atol=1e-5
    ):
        raise ValueError("Expected one normalized vector per text")
    return vectors
