"""Summarize run.py output: python bench/fastapi/report.py results/*.jsonl"""
import json
import sys
from collections import defaultdict
from statistics import median


def load(paths):
    rows = defaultdict(lambda: defaultdict(dict))
    order = []
    for path in paths:
        for line in open(path):
            row = json.loads(line)
            if "body" not in row:
                # The first line describes the run. Tell two storage servers apart.
                suite = row["suite"] + (f" via {row['storage'].rsplit(':')[-1]}" if row["storage"] else "")
                continue
            key = (suite, row["body"])
            if key not in order:
                order.append(key)
            rows[key][row["arm"]][row["round"]] = row
    return order, rows


def compare(first, second, field):
    """Ratio per round, so a slow minute on the machine hits both sides."""
    ratios = sorted(first[r][field] / second[r][field] for r in first.keys() & second.keys())
    return median(ratios), ratios[0], ratios[-1]


def main():
    order, rows = load(sys.argv[1:])
    print("Ratios above 1x mean the second parser needed less. Range is the lowest and highest round.\n")
    print("| Suite | Body | Pair | Time ms | Time ratio (range) | Server CPU ms | CPU ratio (range) | Peak MiB |")
    print("|---|---|---|---|---|---|---|---|")
    for key in order:
        arms = rows[key]
        base, *others = sorted(arms, key=lambda arm: int(arm.split("#")[1]))
        for other in others:
            a, b = arms[base], arms[other]

            def pair(field, digits=1):
                return " / ".join(f"{median(v[field] for v in side.values()):.{digits}f}" for side in (a, b))

            def ratio(field):
                mid, low, high = compare(a, b, field)
                return f"{mid:.2f}x ({low:.2f} to {high:.2f})"

            names = " / ".join(arm.split("#")[0] for arm in (base, other))
            print(f"| {key[0]} | {key[1]} | {names} | {pair('median_ms')} | {ratio('median_ms')} "
                  f"| {pair('cpu_ms')} | {ratio('cpu_ms')} | {pair('peak_mib', 0)} |")


if __name__ == "__main__":
    main()
