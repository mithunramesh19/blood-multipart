"""Compare all held-out layouts against the Python span generator."""
import json
from statistics import median
import sys
from time import perf_counter_ns

from search.blood_split import split as blood
from search.heldout import SPLITS, corpus, split as python


def compare():
    docs, _ = corpus()
    layouts = list(SPLITS)
    for visit in range(2):
        for layout in layouts:
            overlap, headings = SPLITS[layout]

            def scan(fn):
                return [list(fn(doc, 128, overlap, headings)) for doc in docs]

            expected = scan(python)
            if scan(blood) != expected:
                raise ValueError(f"Offset mismatch in {layout}")
            for pair in range(3):
                order = (python, blood) if (visit + pair) % 2 == 0 else (blood, python)
                times = {}
                for fn in order:
                    start = perf_counter_ns()
                    actual = scan(fn)
                    elapsed = perf_counter_ns() - start
                    if actual != expected:
                        raise ValueError(f"Offset mismatch in {layout}")
                    times["python" if fn is python else "blood"] = elapsed / 1e6
                    del actual
                yield dict(layout=layout, visit=visit, pair=pair, order=list(times), ms=times)
        layouts.reverse()


def report(rows):
    layouts = list(SPLITS)
    if len(rows) != 24:
        raise ValueError("Expected six pairs per layout")
    for i, row in enumerate(rows):
        visit, offset = divmod(i, 12)
        layout = (layouts if visit == 0 else layouts[::-1])[offset // 3]
        pair = offset % 3
        order = ["python", "blood"] if (visit + pair) % 2 == 0 else ["blood", "python"]
        if ((row["layout"], row["visit"], row["pair"]) != (layout, visit, pair)
                or row["order"] != order or set(row["ms"]) != set(order)
                or not all(0 < t < float("inf") for t in row["ms"].values())):
            raise ValueError("Invalid pair")
    for layout in layouts:
        group = [row["ms"] for row in rows if row["layout"] == layout]
        print(layout, "Python ms", round(median(r["python"] for r in group), 3),
              "Blood ms", round(median(r["blood"] for r in group), 3),
              "median paired ratio", round(median(r["python"] / r["blood"] for r in group), 2))


if __name__ == "__main__":
    if sys.argv[1:] == ["--report"]:
        report(list(map(json.loads, sys.stdin)))
    else:
        for row in compare():
            print(json.dumps(row))
