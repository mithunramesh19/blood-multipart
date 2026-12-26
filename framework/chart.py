"""Validate a complete run and render medians with min/max whiskers."""
import json
import sys
from statistics import median

import matplotlib.pyplot as plt

from framework.protocol import CLIENTS, SIZES, metrics


def read(source):
    records = list(map(json.loads, source))
    if len(records) < 2:
        raise ValueError("Missing run metadata or completion record")
    meta, *rows, end = records
    if len({w["image"] for w in meta["workers"].values()}) != 1:
        raise ValueError("Different server images")
    if end != {"complete": True} or len(rows) != len(SIZES) * len(CLIENTS) * 8:
        raise ValueError("Expected a complete comparison")
    groups = {}
    for row in rows:
        latencies = row["latency_ms"]
        calculated = metrics(row["size"], row["seconds"], latencies)
        if len(latencies) != 100 or not calculated.items() <= row.items():
            raise ValueError("Inconsistent scores")
        key = row["size"], row["clients"], row["parser"]
        groups.setdefault(key, []).append(row)
    for size in SIZES:
        for clients in CLIENTS:
            for parser in ("python", "blood"):
                if [r["round"] for r in groups[size, clients, parser]] != [1, 2, 3, 4]:
                    raise ValueError("Missing or duplicate round")
    return meta, groups


def chart(groups, destination):
    ink, paper = "#202927", "#faf7ef"
    fig, axes = plt.subplots(2, 3, figsize=(13, 8), facecolor=paper)
    fig.subplots_adjust(top=.77, bottom=.13, hspace=.55, wspace=.23, left=.09, right=.97)
    fig.text(.035, .94, "13    /    FASTAPI     +     UPLOADFILE", weight="bold", color="#99233c")
    fig.text(.035, .87, "What changes when FastAPI calls Blood?", fontsize=24, weight="bold", color=ink)
    series = [("python", "#99233c", "python-multipart"), ("blood", "#147466", "Blood via ctypes")]
    for i, (_, color, name) in enumerate(series):
        fig.text(.035 + i*.18, .82, "●  " + name, weight="bold", color=color)
    fig.text(.48, .82, "Bars show medians   /   Lines span the lowest to highest round", color=ink)
    for row, size in enumerate(SIZES):
        label = ["256 KiB    /    in memory", "2 MiB    /    temporary file"][row]
        fig.text(.022, [.642, .257][row], label, color=ink, fontsize=11, weight="bold", rotation=90, va="center")
        for col, (field, title) in enumerate([("mib_s", "Throughput · MiB/s ↑"),
                                              ("p95_ms", "p95 latency · ms ↓"),
                                              ("rss_mib", "Peak sampled RSS · MiB ↓")]):
            ax = axes[row, col]
            ax.set(facecolor=paper, xticks=range(4), xticklabels=CLIENTS, xlabel="Concurrent clients")
            ax.set_title(title, loc="left", weight="bold", color=ink, pad=9)
            ax.spines[:].set_visible(False)
            ax.tick_params(length=0, pad=6, colors=ink)
            ax.grid(axis="y", color="#ddd9d1")
            ax.set_axisbelow(True)
            for i, (parser, color, _) in enumerate(series):
                values = [[r[field] for r in groups[size, n, parser]] for n in CLIENTS]
                mids = list(map(median, values))
                errors = [[m-min(v) for m,v in zip(mids, values)], [max(v)-m for m,v in zip(mids, values)]]
                ax.bar([x + (i-.5)*.36 for x in range(4)], mids, .32, color=color,
                       yerr=errors, error_kw={"capsize": 3, "elinewidth": 1.2, "ecolor": ink})
    fig.text(.035, .023, "100 uploads per round per parser    /    One Uvicorn worker each    /    HTTP, spooling, readback and SHA-256 included", color=ink)
    fig.savefig(destination, dpi=130)


if __name__ == "__main__":
    # Pool round summaries only for repeats on the same deployment.
    combined = {}
    baseline = None
    for path in sys.argv[2:]:
        with open(path) as source:
            meta, groups = read(source)
        config = {k: v for k, v in meta.items() if k != "workers"}
        config["image"] = meta["workers"]["python"]["image"]
        if baseline is not None and baseline != config:
            raise ValueError("Repeat used a different environment")
        baseline = config
        for key, rounds in groups.items():
            combined.setdefault(key, []).extend(rounds)
    if not combined:
        sys.exit("Usage: python -m framework.chart OUTPUT.png INPUT.jsonl [REPEAT.jsonl ...]")
    chart(combined, sys.argv[1])
