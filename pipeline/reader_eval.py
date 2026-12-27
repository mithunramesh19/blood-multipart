"""Score frozen cases without treating shared model work as four latency samples."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from blood_ingest import Index
from pipeline.reader_cases import groups
from pipeline.reader_trace import diagnose
from pipeline.select_reader import POLICIES, choose_margin
from search.reader import Reader, validate_citation

# Locked before evaluation. Run python -m pipeline.select_reader to reproduce.
THRESHOLD = 6.629652261734009
ENGINES = ("python", "blood")


def classify(group, case, span):
    if span is None:
        return "abstained"
    doc, offset, text = span
    if group == "answerable" and doc == case["doc"] and (offset, text) in case["gold"]:
        return "correct"
    return "wrong"


def selections(windows):
    def raw(candidates):
        return max((w.best() for w in candidates), key=lambda x: x[0], default=(None, None))[1]

    winner, margin = choose_margin(windows)
    return dict(raw=raw(windows), first=raw(w for w in windows if w.rank == 1),
                margin=winner, selective=winner if margin is not None and margin >= THRESHOLD else None), margin


def evaluate(reader, docs, index, group, case):
    hits = index.search(case["question"])
    windows = list(reader.windows(case["question"], hits))
    answers, margin = selections(windows)
    for policy, span in answers.items():
        if span is not None:
            validate_citation(docs, hits[:1] if policy == "first" else hits, span)
    stage = None
    if group == "answerable":
        stage = diagnose(docs, case, hits, windows)["stage"] if windows else "no_context"
    return dict(group=group, id=case["id"], predictions=answers, gap=margin,
                raw_stage=stage, has_context=bool(windows),
                hits=[[d, a, sha256(s.encode()).hexdigest()] for d, a, s in hits])


def evaluate_all(baseline):
    reader = Reader()
    seen = set()
    for group, docs, cases in groups():
        with Index(docs, splitter="python") as py, Index(docs, splitter="blood") as blood:
            if py.rows != blood.rows:
                raise ValueError("Passages differ between engines")
            for case in cases:
                key = group, case["id"]
                if key in seen or key not in baseline:
                    raise ValueError(f"Unexpected case {key}")
                seen.add(key)
                result = evaluate(reader, docs, py, group, case)
                other = evaluate(reader, docs, blood, group, case)
                if result != other:
                    raise ValueError(f"Python and Blood predictions or evidence differ on {key}")
                ref = baseline[key]
                raw = result["predictions"]["raw"]
                if result["hits"] != ref["hits"] or (list(raw) if raw else None) != ref["prediction"]:
                    raise ValueError(f"Changed #75 reference on {key}")
                for engine, row in zip(ENGINES, (result, other)):
                    yield dict(engine=engine, **row, outcomes={
                        p: classify(group, case, row["predictions"][p]) for p in POLICIES})
    if seen != baseline.keys():
        raise ValueError("Extra baseline records")


def load_baseline(path):
    result = {}
    with path.open() as file:
        for row in map(json.loads, file):
            key = row["group"], row["id"]
            if key in result:
                raise ValueError(f"Duplicate reference {key}")
            result[key] = row
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("baseline", type=Path)
    counts = Counter()
    for result in evaluate_all(load_baseline(cli.parse_args().baseline)):
        print(json.dumps(result, allow_nan=False), flush=True)
        for policy, outcome in result["outcomes"].items():
            counts[result["group"], result["engine"], policy, outcome] += 1
    for key, n in sorted(counts.items()):
        print(*key, n, file=sys.stderr)
