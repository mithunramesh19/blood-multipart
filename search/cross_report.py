"""Validate each four-way visit before comparing paired answer times."""
from itertools import batched
import json
from pathlib import Path
from statistics import median
import sys

from search.answer_report import validate
from search.heldout import corpus

ARMS = [("python", "python"), ("blood", "python"), ("python", "blood"), ("blood", "blood")]


def groups(rows):
    docs, cases = corpus()
    questions = [c for c in cases if c["fold"] == "test"][::4]
    if len(questions) != 24 or len(rows) != 192:
        raise ValueError("Expected two passes of 24 four-way visits")
    reference = Path(__file__).with_name("answers.jsonl")
    prior = {r["id"]: (r["doc"], r["offset"], r["length"])
             for r in map(json.loads, reference.read_text().splitlines())}
    for number, ordered in enumerate((rows[:96], rows[96:][::-1]), 1):
        visits = []
        for i, visit in enumerate(batched(ordered, 4)):
            case = questions[i]
            group = {}
            for j, row in enumerate(visit):
                arm = ARMS[(i + j) % 4]
                record = row.copy()
                if record.pop("scanner", None) != arm[1]:
                    raise ValueError("Unexpected scanner")
                span = validate(record, docs, case, number, arm[0])
                if span != prior[case["id"]]:
                    raise ValueError("Answer differs from parser-only control")
                group[arm] = record
            visits.append(group)
        yield visits


def summarize(rows):
    passes = list(groups(rows))
    print("pass group parser splitter n median_ms index_ms paired_ratio wins_vs_python")
    for number, visits in enumerate(passes, 1):
        for label, correct in (("success", True), ("all", None), ("miss", False)):
            group = [g for g in visits if correct is None or g[ARMS[0]]["correct"] is correct]
            if not group:
                continue
            for arm in ARMS:
                times = [g[arm]["total_ms"] for g in group]
                index = [g[arm]["index_ms"] for g in group]
                ratios = [g[ARMS[0]]["total_ms"] / g[arm]["total_ms"] for g in group]
                print(number, label, *arm, len(group), round(median(times), 2),
                      round(median(index), 2), round(median(ratios), 3), sum(r > 1 for r in ratios))

            if correct is True:
                for a, b in ((0, 1), (2, 3), (0, 2), (1, 3)):
                    ratios = [g[ARMS[a]]["total_ms"] / g[ARMS[b]]["total_ms"] for g in group]
                    print(number, ARMS[a], "to", ARMS[b], round(median(ratios), 3),
                          "wins", sum(r > 1 for r in ratios))


if __name__ == "__main__":
    summarize(list(map(json.loads, sys.stdin)))
