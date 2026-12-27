"""Run all three SDK rankers through 192 distinct questions on one index per arm."""
from contextlib import ExitStack
import json
from statistics import median
from time import perf_counter_ns as clock

from blood_ingest import Index
from pipeline.unseen import additional


def measure(docs, cases, rounds=6):
    engines = ["sqlite", "python", "blood"]
    for trial in range(rounds):
        with ExitStack() as stack:
            order = engines[trial % 3:] + engines[:trial % 3]
            if trial >= 3:
                order.reverse()
            indices, setup = {}, {}
            samples = {name: [] for name in engines}
            for name in order:
                start = clock()
                indices[name] = stack.enter_context(Index(docs, splitter="blood", ranker=name))
                setup[name] = (clock()-start)/1e6
            for i, case in enumerate(cases):
                k = i % 3
                predictions = {}
                for name in order[k:] + order[:k]:
                    start = clock()
                    predictions[name] = indices[name].search(case["question"])
                    samples[name].append((clock()-start)/1e6)
                if not predictions["blood"] == predictions["python"] == predictions["sqlite"]:
                    raise ValueError(f"Ordered evidence changed on {case['id']}")
            for name in order:
                yield dict(trial=trial, ranker=name, build_ms=setup[name],
                           median_ms=median(samples[name]), query_ms=samples[name])


if __name__ == "__main__":
    for row in measure(*additional()):
        print(json.dumps(row), flush=True)
