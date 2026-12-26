"""Plot serial ASGI timings only after matching their inputs to the HTTP run."""
from collections import defaultdict
import json
from math import isclose, isfinite
from pathlib import Path
from statistics import mean, median

import matplotlib.pyplot as plt

from formats.report import COLORS, INK, PAPER, SIZES, load
from formats.run import EXTENSIONS, SERVERS

STAGES = ("parser_ms", "spool_ms", "endpoint_ms", "other_ms")


def validate(http, trace_lines):
    identities = {(r["format"], r["kib"]): (r["sha256"], r["size"]) for r in http.values()}
    traces = defaultdict(list)
    # Trace inputs follow sorted directory names ("2048" precedes "256").
    visits = [(ext, kib, limit) for kib in sorted(SIZES, key=str) for ext in EXTENSIONS
              for limit in ((1, 4) if kib == 2048 else (1,))]
    planned = [(ext, kib, parser, limit, n)
               for parser, start in (("python", 1), ("blood", 1), ("blood", 6), ("python", 6))
               for ext, kib, limit in (visits if start == 1 else reversed(visits))
               for n in range(start, start + 5)]
    for row, key in zip(trace_lines, planned, strict=True):
        if (row["format"], row["kib"], row["parser"], row["threshold_mib"], row["round"]) != key:
            raise ValueError("Unexpected trace sequence")
        name = row["format"], row["kib"]
        if identities.get(name) != (row["sha256"], row["size"]):
            raise ValueError("Trace and HTTP inputs differ")
        if row["rolled"] != (row["size"] > row["threshold_mib"] * 1024**2) or row["chunk_size"] != 65536:
            raise ValueError("Unexpected storage path or chunk size")
        times = [row[k] for k in STAGES]
        if not all(isfinite(t) and t > 0 for t in times) or not isclose(sum(times), row["total_ms"]):
            raise ValueError("Invalid timing breakdown")
        traces[*name, row["parser"], row["threshold_mib"]].append(row)
    return traces


def stages(traces, path):
    fig, axes = plt.subplots(1, 2, figsize=(13, 7), facecolor=PAPER)
    fig.subplots_adjust(top=.78, bottom=.15, left=.12, right=.96, wspace=.38)
    fig.text(.04, .92, "Where does one FastAPI request spend time?", weight="bold", size=21, color=INK)
    fig.text(.04, .866, "Direct ASGI   /   fixed 64 KiB chunks   /   mean of 20 requests per bar   /   excludes network", size=12)
    for ax, kib in zip(axes, SIZES):
        ax.set_facecolor(PAPER)
        ax.spines[:].set_visible(False)
        ax.set_title("~256 KiB   /   in memory" if kib == 256 else "~2 MiB   /   temporary file",
                     loc="left", weight="bold", pad=12)
        for y, ext in enumerate(EXTENSIONS):
            for i, parser in enumerate(SERVERS):
                left = 0
                for field, color in zip(STAGES, COLORS):
                    width = mean(r[field] for r in traces[ext, kib, parser, 1])
                    ax.barh(y+.38*i, width, height=.33, left=left, color=color)
                    left += width
        ax.set_yticks([y+.19 for y in range(8)], [e.upper() for e in EXTENSIONS])
        ax.invert_yaxis()
        ax.set_xlabel("Milliseconds per request")
        ax.tick_params(length=0)
    fig.text(.04, .038, "Top Python   /   Bottom Blood", weight="bold")
    for x, label, color in zip((.325, .475, .625, .815), ("Parser", "Write + seek", "Read + hash", "Other"), COLORS):
        fig.text(x, .038, "■", color=color, size=15)
        fig.text(x+.02, .038, label)
    fig.savefig(path, dpi=125)
    plt.close(fig)


def control(runs, path):
    """Compare identical file bytes under two storage policies."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 6), facecolor=PAPER, sharex=True)
    fig.subplots_adjust(top=.75, bottom=.19, left=.115, right=.97, wspace=.37)
    fig.text(.035, .91, "Same ~2 MiB file, different storage threshold", weight="bold", size=21, color=INK)
    fig.text(.035, .845, "Direct ASGI   /   10 requests per median   /   top line first run, bottom line repeat   /   lower is faster", size=12)
    for ax, parser in zip(axes, SERVERS):
        ax.set_facecolor(PAPER)
        ax.spines[:].set_visible(False)
        ax.set_title("Python" if parser == "python" else "Blood via ctypes", loc="left", weight="bold")
        for y, ext in enumerate(EXTENSIONS):
            for i, traces in enumerate(runs):
                values = [median(r["total_ms"] for r in traces[ext, 2048, parser, t]) for t in (1, 4)]
                h = y + i * .37
                ax.plot(values, [h, h], color="#beb9ad", linewidth=2)
                ax.scatter(values, [h, h], c=[COLORS[1], COLORS[0]], s=48, zorder=2)
        ax.set_yticks([y + .185 for y in range(8)], [e.upper() for e in EXTENSIONS])
        ax.margins(y=.07)
        ax.invert_yaxis()
        ax.tick_params(length=0, pad=7)
        ax.set_xlabel("Milliseconds per request")
    axes[0].set_xlim(left=0)  # Set the shared scale after both panels have data.
    fig.text(.11, .045, "●  1 MiB threshold   /   temporary file", weight="bold", color=COLORS[1], size=12)
    fig.text(.57, .045, "●  4 MiB threshold   /   in memory", weight="bold", color=COLORS[0], size=12)
    fig.savefig(path, dpi=125)
    plt.close(fig)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("http", type=Path, nargs="?", default=Path("results/formats-http.jsonl"))
    parser.add_argument("trace", type=Path, nargs="?", default=Path("results/formats-trace.jsonl"))
    parser.add_argument("repeat", type=Path, nargs="?", default=Path("results/formats-repeat.jsonl"))
    parser.add_argument("output", type=Path, nargs="?", default=Path("docs"))
    args = parser.parse_args()
    http = load(list(map(json.loads, args.http.read_text().splitlines())))
    runs = [validate(http, map(json.loads, path.read_text().splitlines()))
            for path in (args.trace, args.repeat)]
    control(runs, args.output / "formats-control.png")
    combined = {key: runs[0][key] + runs[1][key] for key in runs[0]}
    stages(combined, args.output / "formats-stages.png")
