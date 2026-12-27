"""Audit publish-once versus resending documents on every question."""
from itertools import product
import json
from math import ceil, isfinite
from pathlib import Path
from statistics import median
import sys

from pipeline.stress_report import ENGINES, PHASES, check_prediction, citation
from sdk.src.blood_ingest.store import _key

MODES = ("resend", "id")


def encoded_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


def check_cost(row, case, raw_bytes, json_bytes):
    for k in ("peak_rss_kib", "started_ns", "request_bytes", "upload_bytes"):
        if type(row[k]) is not int or row[k] < (0 if k == "upload_bytes" else 1):
            raise ValueError(f"Invalid {k}")
    if row.get("retries", 0) != 0 or row.get("status", 200) != 200:
        raise ValueError("Expected a single successful request")

    stages = ["upload_ms", "snapshot_ms"]
    if row["mode"] == "id":
        expected = encoded_size(dict(snapshot_id=row["snapshot_id"], question=case["question"]))
        if row["upload_ms"] != 0 or row["upload_bytes"] != 0:
            raise ValueError("Unexpected document upload")
    else:
        # Substitute the encoded array length for [] without reserializing the corpus.
        payload = dict(docs=[], splitter=row["engine"])
        if case is not None:
            payload["question"] = case["question"]
        expected = encoded_size(payload) - 2 + json_bytes
        if row["upload_bytes"] != raw_bytes:
            raise ValueError("Wrong document byte count")
    if row["request_bytes"] != expected:
        raise ValueError("Wrong JSON body length")
    if case is not None:
        stages.extend(("query_ms", "reader_ms"))
    for k in [*stages, "total_ms"]:
        v = row[k]
        if type(v) not in (float, int) or not isfinite(v) or v < 0:
            raise ValueError(f"Invalid {k}")
    if row["total_ms"] <= 0 or sum(row[k] for k in stages) > row["total_ms"] + .01:
        raise ValueError("Invalid end-to-end time")


def end_ns(row):
    return row["started_ns"] + round(row["total_ms"] * 1e6)


def report(rows, docs, cases, baseline):
    questions = {c["id"]: (i % 2, c) for i, c in enumerate(cases)}
    if len(cases) != 48 or len(questions) != 48:
        raise ValueError("Expected 48 distinct questions")
    frozen = {}
    for row in baseline:
        if row["parser"] == row["splitter"] == "python":
            q = row["id"]
            if q in frozen or q not in questions:
                raise ValueError("Wrong baseline question")
            frozen[q] = citation(row, docs, questions[q][1])
    if frozen.keys() != questions.keys():
        raise ValueError("Missing Python baseline")

    raw_bytes = sum(len(d.encode()) for d in docs)
    json_bytes = encoded_size(docs)
    pending = set(product(PHASES, ENGINES, MODES, questions))
    # Replay from the checkout without installing the wheel or loading native libraries.
    expected_ids = {engine: _key(docs, engine) for engine in ENGINES}
    publications, queries, workers = {}, {}, {}
    for row in rows:
        phase, engine, mode, p = (row[k] for k in ("phase", "engine", "mode", "producer"))
        if type(p) is not int or p not in (0, 1) or engine not in ENGINES:
            raise ValueError("Unexpected producer or engine")
        worker = row["worker"], row["instance"]
        if (not all(isinstance(s, str) and s for s in worker)
                or workers.setdefault((phase, p), worker) != worker):
            raise ValueError("Reader changed within phase")
        if row["snapshot_id"] != expected_ids[engine]:
            raise ValueError("Wrong snapshot ID for these documents and splitter")
        if mode == "publish":
            if phase != "cold" or p or engine in publications or row.get("built") is not True:
                raise ValueError("Expected one publication per engine on producer zero")
            publications[engine] = row
            case = None
        else:
            key = phase, engine, mode, row["id"]
            if mode == "resend" and "built" not in row:
                raise ValueError("Missing build status on full upload")
            if key not in pending or row.get("built", False) is not False:
                raise ValueError("Unexpected query or rebuild")
            pending.remove(key)
            producer, case = questions[row["id"]]
            if producer != p:
                raise ValueError("Producer changed")
            check_prediction(row, docs, case, frozen[row["id"]])
            queries[key] = row
        check_cost(row, case, raw_bytes, json_bytes)

    if pending or len(publications) != 2:
        raise ValueError("Incomplete matrix")
    if len({instance for _, instance in workers.values()}) != 4:
        raise ValueError("Expected four distinct reader processes")
    # The publisher finishes both builds before the first pair of producers starts.
    first, second = sorted(publications.values(), key=lambda r: r["started_ns"])
    if end_ns(first) > second["started_ns"]:
        raise ValueError("Overlapping requests from the single publisher")
    barrier = end_ns(second)
    for phase in PHASES:
        ends = [barrier, barrier]
        concurrent = False
        requests = (r for r in queries.values() if r["phase"] == phase)
        for row in sorted(requests, key=lambda r: r["started_ns"]):
            p = row["producer"]
            if row["started_ns"] < ends[p]:
                raise ValueError("Overlapping requests from one producer or across phases")
            if row["started_ns"] < ends[1-p]:
                concurrent = True
            ends[p] = end_ns(row)
        if not concurrent:
            raise ValueError("No simultaneous producer requests")
        barrier = max(ends)

    print("publication engine total_ms upload_bytes request_bytes")
    for engine, r in publications.items():
        print("publish", engine, round(r["total_ms"], 2), r["upload_bytes"], r["request_bytes"])
    print("phase engine mode exact attempts p50_ms p95_ms upload_bytes request_bytes")
    for phase, engine, mode in product(PHASES, ENGINES, MODES):
        arm = [queries[phase, engine, mode, q] for q in questions]
        times = sorted(r["total_ms"] for r in arm)
        print(phase, engine, mode, sum(r["correct"] for r in arm), len(arm),
              round(median(times), 2), round(times[ceil(.95*len(times))-1], 2),
              sum(r["upload_bytes"] for r in arm), sum(r["request_bytes"] for r in arm))
    print("engine mode requests_including_publication upload_bytes request_bytes")
    for engine, mode in product(ENGINES, MODES):
        arm = [r for r in queries.values() if r["engine"] == engine and r["mode"] == mode]
        if mode == "id":
            arm.append(publications[engine])
        print(engine, mode, len(arm), sum(r["upload_bytes"] for r in arm),
              sum(r["request_bytes"] for r in arm))
    print("phase comparison arm paired_correct wins median_speedup")
    for phase in PHASES:
        for arm in (*ENGINES, *MODES):
            if arm in ENGINES:
                label, a, b = "id", (arm, "resend"), (arm, "id")
            else:
                label, a, b = "blood", ("python", arm), ("blood", arm)
            ratios = [queries[phase, *a, q]["total_ms"] / queries[phase, *b, q]["total_ms"]
                      for q in questions if queries[phase, *a, q]["correct"]]
            print(phase, label, arm, len(ratios), sum(x > 1 for x in ratios),
                  round(median(ratios), 3) if ratios else "-")


if __name__ == "__main__":
    from pipeline.unseen import cohort

    with Path(__file__).with_name("unseen.jsonl").open() as baseline:
        report(map(json.loads, sys.stdin), *cohort(), map(json.loads, baseline))
