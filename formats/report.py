"""Validate paired HTTP observations and plot every visit."""
from itertools import product
import argparse
import json
from math import isfinite
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from formats.run import CLIENTS, EXTENSIONS, SERVERS
from framework.protocol import metrics

SIZES = (256, 2048)
PAPER, INK = "#faf7ef", "#202927"
COLORS = ("#126c60", "#ab3049", "#d49633", "#c8c7bb")


def load(http_lines):
    """Reject missing, duplicated or unpaired cells before drawing a comparison."""
    if len(http_lines) < 3 or http_lines[-1] != {"complete": True}:
        raise ValueError("Incomplete HTTP run")
    workers = http_lines[0]["workers"]
    if set(workers) != set(SERVERS) or len({w["image"] for w in workers.values()}) != 1:
        raise ValueError("Expected two workers from one image")
    http, identities = {}, {}
    for row in http_lines[1:-1]:
        file = row["format"], row["kib"]
        key = (*file, row["clients"], row["visit"], row["parser"])
        identity = row["sha256"], row["size"]
        if identities.setdefault(file, identity) != identity or key in http:
            raise ValueError(f"Unpaired or duplicated HTTP result {key}")
        if abs(row["size"] / (row["kib"] * 1024) - 1) > .05:
            raise ValueError("Wrong file size")
        values = (row["seconds"], row["rss_mib"], *row["latency_ms"])
        if row["samples"] < 2 or any(not isfinite(v) or v <= 0 for v in values):
            raise ValueError("Invalid time or memory sample")
        scores = metrics(row["size"], row["seconds"], row["latency_ms"])
        if len(row["latency_ms"]) != 100 or not scores.items() <= row.items():
            raise ValueError("Inconsistent HTTP scores")
        http[key] = row
    if set(http) != set(product(EXTENSIONS, SIZES, CLIENTS, (1, 2), SERVERS)):
        raise ValueError("Incomplete HTTP matrix")

    files = list(product(SIZES, EXTENSIONS))
    planned = [(ext, kib, clients, visit, name)
               for visit in (1, 2)
               for kib, ext in (files if visit == 1 else reversed(files))
               for clients in CLIENTS
               for name in (SERVERS if visit == 1 else reversed(SERVERS))]
    if list(http) != planned:
        raise ValueError("Unexpected visit order")
    return http


def ratios(http, ext, kib, clients, metric):
    return [http[ext, kib, clients, visit, "blood"][metric] /
            http[ext, kib, clients, visit, "python"][metric] for visit in (1, 2)]


def matrix(http, metric, title, path):
    """Show both observations. Color only when both clear a descriptive 5% band."""
    fig, ax = plt.subplots(figsize=(13, 7), facecolor=PAPER)
    ax.set_position([0, 0, 1, 1])
    ax.set(xlim=(-1.3, 8.6), ylim=(9.95, -3.1))
    ax.axis("off")
    ax.text(-1, -2.27, title, size=20, weight="bold", color=INK)
    ax.text(-1, -1.65, "Blood ÷ Python     /     first pass  ·  reversed order     /     1.00 means equal", size=12)
    for col, (kib, clients) in enumerate(product(SIZES, CLIENTS)):
        x = col + (0.25 if kib == 2048 else 0)
        if clients == 1:
            label = "~256 KiB   /   in memory" if kib == 256 else "~2 MiB   /   temporary file"
            ax.text(x, -.96, label, weight="bold", size=13)
        ax.text(x+.48, -.3, f"{clients} client" + ("s" if clients > 1 else ""), ha="center", size=11)
        for y, ext in enumerate(EXTENSIONS):
            if col == 0:
                ax.text(-1, y+.56, ext.upper(), weight="bold", size=11, color=INK)
            a, b = ratios(http, ext, kib, clients, metric)
            high, low = min(a, b) > 1.05, max(a, b) < .95
            if metric != "mib_s":
                high, low = low, high
            color = "#b7e2d6" if high else "#f0c8cc" if low else "#ebe8df"
            ax.add_patch(Rectangle((x, y), .97, .92, color=color))
            ax.text(x+.485, y+.48, f"{a:.2f} · {b:.2f}", ha="center", va="center", size=10, color=INK)
    for x, text, color in [(-1, "Blood ahead twice", COLORS[0]), (1.15, "Python ahead twice", COLORS[1]),
                           (3.55, "Neutral if mixed or either ratio is within 5% of 1.00", INK)]:
        ax.text(x, 8.68, text, color=color, size=11, weight="bold")
    ax.text(-1, 9.41, "100 uploads per cell per pass per parser. Shading is a reading aid, not a significance test.", size=11)
    fig.savefig(path, dpi=125)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", default=Path("results/formats-http.jsonl"))
    parser.add_argument("output", type=Path, nargs="?", default=Path("docs"))
    args = parser.parse_args()
    http = load(list(map(json.loads, args.source.read_text().splitlines())))
    matrix(http, "mib_s", "Upload throughput   /   higher is faster", args.output / "formats-speed.png")
    matrix(http, "p95_ms", "p95 latency   /   lower is faster", args.output / "formats-latency.png")
    matrix(http, "rss_mib", "Peak sampled worker RSS   /   lower uses less memory", args.output / "formats-memory.png")
