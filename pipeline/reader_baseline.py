"""Capture the #75 reader predictions before evaluating alternative policies."""
from hashlib import sha256
import json
from pathlib import Path

from blood_ingest import Index
from pipeline.reader_cases import groups
from search import reader


def baseline():
    if sha256(Path(reader.__file__).read_bytes()).hexdigest() != "1a1acaac2b9868c5ab395328318dd881fe307fb228ed4fd215677a22b9de321e":
        raise ValueError("Run from an archive of f00ed29, with the evaluation checkout on PYTHONPATH")
    model = reader.Reader()
    for name, docs, cases in groups():
        with Index(docs, splitter="python") as index:
            for case in cases:
                hits = index.search(case["question"])
                prediction = model.answer(case["question"], hits)
                if prediction is not None:
                    reader.validate_citation(docs, hits, prediction)
                yield dict(group=name, id=case["id"], prediction=prediction,
                           hits=[[d, offset, sha256(text.encode()).hexdigest()] for d, offset, text in hits])


if __name__ == "__main__":
    for result in baseline():
        print(json.dumps(result), flush=True)
