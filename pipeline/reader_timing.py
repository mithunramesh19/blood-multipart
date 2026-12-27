"""Time independent reader decisions on a fixed panel, including refusals."""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from blood_ingest import SnapshotStore
from pipeline.reader_cases import groups
from pipeline.reader_eval import ENGINES, THRESHOLD, classify
from pipeline.select_reader import POLICIES, decide
from search.reader import Reader, validate_citation


def panel():
    chosen = []
    for name, count in (("answerable", 16), ("impossible", 8), ("removed", 8)):
        cases = [(docs, c) for group, docs, rows in groups() if name == group for c in rows]
        cases.sort(key=lambda pair: sha256(("timing-v1:" + pair[1]["id"]).encode()).digest())
        if len(cases) < count:
            raise ValueError(f"Incomplete {name} timing panel")
        chosen.extend((name, docs, case) for docs, case in cases[:count])
    return chosen


def schedule(cases, reverse):
    pairs = list(product(POLICIES, ENGINES))
    for trial in range(3):
        for i, item in enumerate(cases):
            offset = (i + 3 * trial) % len(pairs)
            order = pairs[offset:] + pairs[:offset]
            if reverse:
                order.reverse()
            for slot, (policy, engine) in enumerate(order):
                yield trial, slot, item, policy, engine


def measure(reader, docs, question, engine, policy):
    with TemporaryDirectory() as folder:
        store = SnapshotStore(folder)
        start = perf_counter_ns()
        key, built = store.ensure(docs, splitter=engine)
        published = perf_counter_ns()
        if not built:
            raise ValueError("Cold store unexpectedly hit cache")
        rows = []
        for phase in ("cold", "warm"):
            if phase == "warm":
                start = published = perf_counter_ns()
            hits = store.search(key, question)
            opened = perf_counter_ns()
            span, gap = decide(reader, question, hits, policy, THRESHOLD)
            selected = perf_counter_ns()
            if span is not None:
                validate_citation(docs, hits[:1] if policy == "first" else hits, span)
            end = perf_counter_ns()
            rows.append(dict(phase=phase, snapshot=key, built=phase == "cold", span=span,
                             gap=gap, hits=hits, build_ns=published-start, search_ns=opened-published,
                             reader_ns=selected-opened, cite_ns=end-selected, total_ns=end-start))
        return rows


def run(quality, reverse=False):
    expected = {}
    with Path(quality).open() as file:
        for row in map(json.loads, file):
            key = row["group"], row["id"], row["engine"]
            if key in expected:
                raise ValueError(f"Duplicate decision {key}")
            expected[key] = row
    cases = panel()
    start = perf_counter_ns()
    reader = Reader()
    print("model_init_ns", perf_counter_ns()-start, file=sys.stderr)
    reader.answer("What is the capital of France?", [(0, 0, "The capital of France is Paris.")])
    for trial, slot, (group, docs, case), policy, engine in schedule(cases, reverse):
        ref = expected[group, case["id"], engine]
        for row in measure(reader, docs, case["question"], engine, policy):
            verify(row, ref, policy)
            yield dict(trial=trial, slot=slot, group=group, id=case["id"], engine=engine,
                       policy=policy, threshold=THRESHOLD, outcome=classify(group, case, row["span"]),
                       document_bytes=[len(d.encode()) for d in docs],
                       question_bytes=len(case["question"].encode()), **row)


def verify(row, ref, policy):
    row["hits"] = [[d, a, sha256(s.encode()).hexdigest()] for d, a, s in row["hits"]]
    span = list(row["span"]) if row["span"] else None
    gap = ref["gap"] if policy in ("margin", "selective") else None
    if row["hits"] != ref["hits"] or span != ref["predictions"][policy] or row["gap"] != gap:
        raise ValueError(f"Snapshot drift for {ref['group']} {ref['id']} {policy}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("quality", type=Path)
    cli.add_argument("--reverse", action="store_true", help="Mirror slot order for the second block")
    args = cli.parse_args()
    for record in run(args.quality, args.reverse):
        print(json.dumps(record, allow_nan=False), flush=True)
