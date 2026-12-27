"""Control measurement without upload, network or JSON serialization."""
import json

from pipeline.worker import answer
from search.heldout import corpus
from search.reader import Reader


def measure():
    docs, cases = corpus()
    reader = Reader()
    order = ("python", "blood")
    for splitter in order:
        answer(dict(docs=docs, question=cases[0]["question"], splitter=splitter), reader)
    tests = [case for case in cases if case["fold"] == "test"][::8]
    for i, case in enumerate(tests):
        reference = None
        for splitter in order if i % 2 == 0 else order[::-1]:
            result = answer(dict(docs=docs, question=case["question"], splitter=splitter), reader)
            if not result:
                raise ValueError("Missing citation")
            prediction = tuple(result[k] for k in ("doc", "offset", "answer", "passages"))
            if reference is not None and prediction != reference:
                raise ValueError("Splitters disagree")
            reference = prediction
            doc, offset, text, _ = prediction
            correct = doc == case["doc"] and (offset, text) in case["gold"]
            yield dict(id=case["id"], splitter=splitter, correct=correct, **result)


if __name__ == "__main__":
    for row in measure():
        print(json.dumps(row))
