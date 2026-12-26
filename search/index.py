"""Exact cosine search over a small, request-local collection."""
from time import perf_counter_ns

from search.chunks import passages
from search.embeddings import embed


class Index:
    def __init__(self, model):
        self.model = model
        self.documents = []

    def add(self, name, text, *, words=128):
        start = perf_counter_ns()
        spans = list(passages(text, words))
        texts = [text[a:b] for a, b in spans]
        chunked = perf_counter_ns()
        vectors = embed(self.model, texts)
        embedded = perf_counter_ns()
        self.documents.append((name, text, spans, vectors))
        indexed = perf_counter_ns()
        return dict(passages=len(spans), chunk_ms=(chunked - start) / 1e6,
                    embed_ms=(embedded - chunked) / 1e6, index_ms=(indexed - embedded) / 1e6)

    def search(self, query):
        vector, = embed(self.model, [query])
        best = None
        score = float("-inf")
        for name, text, spans, vectors in self.documents:
            scores = vectors @ vector
            i = scores.argmax()
            if scores[i] > score:
                score = scores[i]
                start, end = spans[i]
                best = name, start, text[start:end]
        return best
