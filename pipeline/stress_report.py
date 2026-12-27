"""Validate indexed Job results against the frozen four-arm HTTP benchmark."""
from collections import Counter
from itertools import product
from math import ceil, isfinite
from statistics import median

PHASES = ("cold", "restarted")
ENGINES = ("python", "blood")


def citation(row, docs, case):
    doc, offset, text = row["doc"], row["offset"], row["answer"]
    if (type(doc) is not int or not 0 <= doc < len(docs) or type(offset) is not int or
            offset < 0 or not isinstance(text, str) or not text or
            not docs[doc].startswith(text, offset)):
        raise ValueError("Invalid source citation")
    exact = doc == case["doc"] and (offset, text) in case["gold"]
    if row["correct"] is not exact:
        raise ValueError("Incorrect label")
    return doc, offset, text


def check_prediction(row, docs, case, expected):
    actual = citation(row, docs, case)
    if actual != expected:
        def span(prediction):
            doc, offset, answer = prediction
            return doc, offset, len(answer)

        raise ValueError(
            f"Citation changed from frozen prediction: id={case['id']} phase={row['phase']} "
            f"engine={row['engine']} mode={row.get('mode', 'stress')} producer={row['producer']} "
            f"expected={span(expected)} actual={span(actual)}"
        )


def report(rows, docs, cases, baseline):
    ids = {case["id"]: i for i, case in enumerate(cases)}
    if len(ids) != 48 or len(cases) != len(ids):
        raise ValueError("Expected 48 distinct questions")

    frozen = {}
    pending = set(product(ids, ENGINES, ENGINES))
    for row in baseline:
        q = row["id"]
        key = q, row["parser"], row["splitter"]
        if key not in pending:
            raise ValueError("Unexpected baseline question or arm")
        pending.remove(key)
        ref = citation(row, docs, cases[ids[q]])
        if frozen.setdefault(q, ref) != ref:
            raise ValueError("Baseline predictions disagree")
    if pending or len(baseline) != 192:
        raise ValueError("Incomplete baseline")

    by_id, instances, keys = {}, {}, {}
    builds = Counter()
    for row in rows:
        phase, producer, engine, q = (row[k] for k in ("phase", "producer", "engine", "id"))
        key = phase, engine, q
        if (key in by_id or phase not in PHASES or engine not in ENGINES or q not in ids or
                type(producer) is not int or producer != ids[q] % 2):
            raise ValueError("Unexpected or repeated stress row")
        check_prediction(row, docs, cases[ids[q]], frozen[q])
        for k in ("worker", "instance", "key"):
            if not isinstance(row[k], str) or not row[k]:
                raise ValueError(f"Invalid {k}")
        identity = row["worker"], row["instance"]
        if instances.setdefault((phase, producer), identity) != identity:
            raise ValueError("Producer changed worker during phase")
        if keys.setdefault(engine, row["key"]) != row["key"]:
            raise ValueError("Snapshot key changed")
        if type(row["built"]) is not bool:
            raise ValueError("Invalid build flag")
        if row["built"]:
            builds[phase, engine] += 1
        for k in ("started_ns", "retries", "peak_rss_kib"):
            if type(row[k]) is not int or row[k] < (0 if k == "retries" else 1):
                raise ValueError(f"Invalid {k}")
        stages = ("upload_ms", "snapshot_ms", "query_ms", "reader_ms")
        for k in (*stages, "total_ms"):
            x = row[k]
            if type(x) not in (float, int) or not isfinite(x) or x < 0:
                raise ValueError(f"Invalid {k}")
        if row["retries"] > 4:
            raise ValueError("Retry budget exceeded")
        minimum = sum(row[k] for k in stages) + 1000 * row["retries"]
        if row["total_ms"] <= 0 or minimum > row["total_ms"] + .01:
            raise ValueError("Invalid request clock")
        by_id[key] = row
    if len(by_id) != 192 or len(set(keys.values())) != 2:
        raise ValueError("Incomplete matrix or shared engine key")
    if len({instance for _, instance in instances.values()}) != 4:
        raise ValueError("Expected four distinct worker processes across both phases")
    if builds != Counter({("cold", e): 1 for e in ENGINES}):
        raise ValueError("Expected exactly one cold build per engine")

    for phase in PHASES:
        windows = []
        for producer in (0, 1):
            attempts = [r for r in rows if (r["phase"], r["producer"]) == (phase, producer)]
            windows.append((min(r["started_ns"] for r in attempts),
                            max(r["started_ns"] + round(r["total_ms"]*1e6) for r in attempts)))
        if max(a for a, _ in windows) >= min(b for _, b in windows):
            raise ValueError("Producer time windows do not overlap")

    print("phase engine exact attempts retries p50_ms p95_ms peak_rss_kib")
    for phase in PHASES:
        good = {}
        for engine in ENGINES:
            group = [by_id[phase, engine, q] for q in ids]
            times = sorted(r["total_ms"] for r in group)
            good[engine] = [r["total_ms"] for r in group if r["correct"]]
            print(phase, engine, len(good[engine]), len(group), sum(r["retries"] for r in group),
                  round(median(times), 2), round(times[ceil(.95*len(times))-1], 2),
                  max(r["peak_rss_kib"] for r in group))
        ratios = [a/b for a, b in zip(good["python"], good["blood"], strict=True)]
        print(phase, "Blood wins", sum(x > 1 for x in ratios), "of", len(ratios),
              "paired median speedup", round(median(ratios), 3) if ratios else "-")
