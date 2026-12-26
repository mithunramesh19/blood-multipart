"""Paired scanner trials. Change the scanner only between complete bursts."""
import asyncio
import json
import sys
from unittest.mock import patch

from search.benchmark import fixture, measure
from search.burst import burst
from search.chunks import passages, word_spans
from search.embeddings import load_model


def compare(workers, reverse):
    model = load_model()
    body, docs = fixture()
    for text in docs:
        if list(passages(text)) != list(word_spans(text)):
            raise ValueError("Passage offsets changed")
    scanners = [word_spans, passages]
    if reverse:
        scanners.reverse()
    for scanner in scanners:
        with patch("search.index.passages", scanner):
            asyncio.run(measure(model, body, docs))
    for _ in range(3):
        for scanner in scanners:
            with patch("search.index.passages", scanner):
                row = burst(model, body, docs, workers)
            print(json.dumps(dict(scanner=scanner.__name__, **row)))
        scanners.reverse()


if __name__ == "__main__":
    compare(int(sys.argv[1]), sys.argv[2] == "reverse")
