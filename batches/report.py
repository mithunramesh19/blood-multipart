"""Check a saved run before charting the two 100-client bursts."""
from itertools import product
import json
from math import isfinite
from pathlib import Path
import sys

from batches.run import TOTAL
from framework.protocol import metrics


def check(lines):
    if len(lines) != 50 or lines[0]["total_bytes"] != TOTAL or lines[-1] != {"complete": True}:
        raise ValueError("Incomplete run")
    rows = lines[1:-1]
    cases = list(product((1, 4), (1, 2, 8), (1, 100), ("python", "blood")))
    for i, (row, case) in enumerate(zip(rows, cases + cases[::-1], strict=True)):
        threshold, files, clients, parser = case
        if (row["threshold_mib"], row["files"], row["clients"], row["parser"]) != case:
            raise ValueError("Wrong cell order")
        if row["visit"] != 1 + i // len(cases) or row["rolled"] != int(threshold == files == 1):
            raise ValueError("Wrong visit or storage path")
        times = row["latency_ms"]
        if len(times) != row["requests"] or len(times) != (10 if clients == 1 else clients):
            raise ValueError("Missing response")
        if any(not isfinite(v) or v <= 0 for v in (*times, row["seconds"], row["idle_mib"], row["peak_mib"])):
            raise ValueError("Invalid sample")
        if not metrics(TOTAL, row["seconds"], times).items() <= row.items():
            raise ValueError("Invalid HTTP scores")
        if row["samples"] < 2 or row["growth_mib"] != row["peak_mib"] - row["idle_mib"] or row["growth_mib"] < 0:
            raise ValueError("Invalid memory samples")
    return rows


def plot(rows, output):
    import matplotlib.pyplot as plt

    paper, ink = "#faf7ef", "#202927"
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.6), facecolor=paper)
    fig.subplots_adjust(left=.17, right=.97, top=.73, bottom=.18, wspace=.19)
    fig.text(.04, .91, "Same 2 MiB upload, different file counts", size=22, color=ink, weight="bold")
    fig.text(.04, .836, "100 clients   /   one request each   /   two passes in opposite order   /   separate Uvicorn processes", size=12)
    labels = [f"{p}    {n}" for n in ("1 × 2 MiB", "2 × 1 MiB", "8 × 256 KiB") for p in ("Python", "Blood")]
    for ax, (field, title) in zip(axes, [("growth_mib", "Worker RSS growth · MiB"),
                                       ("mib_s", "Throughput · MiB/s"), ("p95_ms", "p95 latency · ms")]):
        ax.set_facecolor(paper)
        ax.spines[:].set_visible(False)
        ax.set_title(title, loc="left", weight="bold", pad=10)
        ax.set_yticks(range(6), labels if ax is axes[0] else [""] * 6)
        ax.set_ylim(5.5, -.5)
        ax.tick_params(length=0, pad=6)
        ax.grid(axis="x", color="#dedbd1")
        for y in (1.5, 3.5):
            ax.axhline(y, color="#c4c1b9")
        for row in rows:
            if row["clients"] != 100:
                continue
            y = (1, 2, 8).index(row["files"]) * 2 + int(row["parser"] == "blood")
            default = row["threshold_mib"] == 1
            ax.scatter(row[field], y + (-.16 if default else .16), s=55, zorder=3,
                       c="#a42745" if default else "#126c60", marker="o" if row["visit"] == 1 else "x")
        ax.set_xlim(left=0)
    fig.text(.05, .055, "1 MiB threshold", color="#a42745", weight="bold")
    fig.text(.215, .055, "4 MiB threshold", color="#126c60", weight="bold")
    fig.text(.39, .055, "●  First pass     ×  Reverse pass      /      Only the single file at 1 MiB rolled over.", color=ink)
    fig.savefig(output, dpi=130)


if __name__ == "__main__":
    rows = check(list(map(json.loads, Path(sys.argv[1]).read_text().splitlines())))
    plot(rows, sys.argv[2])
