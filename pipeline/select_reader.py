"""Opt-in reader policies. No labels or corpus metadata enter the decision."""
from dataclasses import replace
import json
from math import isfinite
from statistics import quantiles

import numpy as np

from blood_ingest import Index
from pipeline.reader_trace import development
from search.reader import Reader

POLICIES = ("raw", "first", "margin", "selective")


def local_margin(window):
    if not np.isfinite(window.starts).all() or not np.isfinite(window.ends).all():
        raise ValueError("Non-finite window logits")
    score, span = window.best()
    if not isfinite(score):
        raise ValueError("Invalid reader score")
    _, offset, answer = span
    start = offset - window.base
    # A rival must fit entirely to the left or the right of the best span.
    left = sum(b <= start for _, b in window.offsets)
    right = sum(a < start + len(answer) for a, _ in window.offsets)
    rivals = []
    for side in (slice(0, left), slice(right, None)):
        if window.offsets[side]:
            other = replace(window, offsets=window.offsets[side],
                            starts=window.starts[side], ends=window.ends[side])
            rivals.append(other.best()[0])
    gap = score - max(rivals) if rivals else 0.0
    if not isfinite(gap):
        raise ValueError("Invalid margin")
    return span, gap


def decide(reader, question, hits, policy, threshold=None):
    if policy == "raw":
        return reader.answer(question, hits), None
    if policy == "first":
        return reader.answer(question, hits[:1]), None
    if policy not in ("margin", "selective"):
        raise ValueError("Unknown selector")
    if policy == "selective" and (threshold is None or not isfinite(threshold) or threshold < 0):
        raise ValueError("Expected a frozen nonnegative threshold")
    return choose_margin(reader.windows(question, hits), threshold if policy == "selective" else None)


def choose_margin(windows, threshold=None):
    candidates = (local_margin(w) for w in windows)
    answer, gap = max(candidates, key=lambda x: x[1], default=(None, None))
    if threshold is not None and gap is not None and gap < threshold:
        return None, gap
    return answer, gap


def calibrate():
    docs, cases = development()
    reader = Reader()
    gaps = {}
    with Index(docs, splitter="python") as index:
        for case in cases:
            q = case["question"]
            _, gap = decide(reader, q, index.search(q), "margin")
            gaps[case["id"]] = gap
    if len(gaps) != 96 or None in gaps.values():
        raise ValueError("Incomplete development set")
    return dict(gaps=gaps, threshold=quantiles(gaps.values(), n=4, method="inclusive")[0])


if __name__ == "__main__":
    print(json.dumps(calibrate(), allow_nan=False))
