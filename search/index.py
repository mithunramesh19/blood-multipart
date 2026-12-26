"""Exact cosine search over a small, request-local collection."""
from search.chunks import passages
from search.embeddings import embed


class Index:
    def __init__(self, model):
        self.model = model
        self.documents = []

    def add(self, name, text):
        spans = list(passages(text))
        vectors = embed(self.model, [text[a:b] for a, b in spans])
        self.documents.append((name, text, spans, vectors))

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
