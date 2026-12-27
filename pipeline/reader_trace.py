"""Locate a miss in the fixed retrieval, tokenization and span-selection pipeline."""
from collections import Counter
import json
from math import isfinite
import sys
from time import perf_counter_ns

from blood_ingest import Index
from pipeline.gateway import cited
from pipeline.unseen import cohort
from search.reader import MAX_PIECES, Reader, validate_citation


def development():
    docs, first = cohort()
    _, sixth = cohort(slice(5, 6))
    return docs, first + sixth


def can_form(window, references):
    """Check token boundaries and the reader's span budget without scoring labels."""
    for doc, start, answer in references:
        if doc != window.doc:
            continue
        for i, (left, _) in enumerate(window.offsets):
            if window.base + left == start:
                if any(end == left + len(answer) for _, end in window.offsets[i:i + MAX_PIECES]):
                    return True
    return False


def diagnose(docs, case, hits, windows):
    windows = list(windows)
    hits = hits[:3]
    refs = {(case["doc"], a, s) for a, s in case["gold"]}
    ranks = [i for i, (doc, a, passage) in enumerate(hits, 1)
             if any(doc == d and start >= a and passage.startswith(text, start - a)
                    for d, start, text in refs)]
    choices = [(w.rank, *w.best()) for w in windows]
    if not choices:
        raise ValueError("Missing reader output")
    for rank, score, span in choices:
        if not isfinite(score) or span is None:
            raise ValueError("Invalid reader score")
        validate_citation(docs, [hits[rank-1]], span)
    winner, _, answer = max(choices, key=lambda c: c[1])
    if cited(docs, case, *answer):
        stage = "exact"
    elif not ranks:
        stage = "outside_top_three"
    elif not any(can_form(w, refs) for w in windows):
        stage = "not_representable"
    elif any(span in refs for _, _, span in choices):
        stage = "lost_across_windows"
    else:
        stage = "lost_in_window"
    return dict(id=case["id"], stage=stage, reference_ranks=ranks,
                winner=winner, prediction=answer, choices=choices)


def run():
    docs, cases = development()
    reader = Reader()
    with Index(docs, splitter="python") as py, Index(docs, splitter="blood") as blood:
        if py.rows != blood.rows:
            raise ValueError("Passage boundaries differ")
        for case in cases:
            question = case["question"]
            hits = py.search(question)
            if hits != blood.search(question):
                raise ValueError("Ranked evidence differs")
            start = perf_counter_ns()
            windows = list(reader.windows(question, hits))
            elapsed = (perf_counter_ns() - start) / 1e6
            yield dict(**diagnose(docs, case, hits, windows), model_and_tokens_ms=elapsed)


if __name__ == "__main__":
    counts = Counter()
    for row in run():
        counts[row["stage"]] += 1
        print(json.dumps(row), flush=True)
    print(dict(counts), file=sys.stderr)
