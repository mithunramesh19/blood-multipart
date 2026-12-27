"""Charge publication and compare reopening by contents versus an issued ID."""
import argparse
import json
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns as now

from blood_ingest import Index, SnapshotStore
from pipeline.unseen import cohort


def measure(trials):
    docs, cases = cohort()
    with Index(docs, splitter="python") as oracle:
        expected = [oracle.search(q["question"]) for q in cases]
    for trial in range(trials):
        order = ["python", "blood"]
        if trial % 2:
            order.reverse()
        with TemporaryDirectory() as folder:
            for engine in order:
                store = SnapshotStore(folder)
                start = now()
                key, built = store.ensure(docs, splitter=engine)
                published = now()
                if not built:
                    raise ValueError("Cold build skipped")
                timings = {"id": [], "contents": []}
                for i, (q, reference) in enumerate(zip(cases, expected, strict=True)):
                    modes = ["id", "contents"]
                    if (trial + i) % 2:
                        modes.reverse()
                    for mode in modes:
                        start_read = now()
                        current = key if mode == "id" else store.publish(docs, splitter=engine)
                        hits = store.search(current, q["question"])
                        elapsed = (now()-start_read)/1e6
                        if current != key or hits != reference:
                            raise ValueError("Snapshot changed the ranked evidence")
                        timings[mode].append(elapsed)
                yield dict(trial=trial, engine=engine, publish_ms=(published-start)/1e6,
                           questions=len(cases), id_ms=median(timings["id"]),
                           contents_ms=median(timings["contents"]), times=timings)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--smoke", action="store_true")
    for row in measure(1 if cli.parse_args().smoke else 6):
        print(json.dumps(row), flush=True)
