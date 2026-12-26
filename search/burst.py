"""One fixed burst, at most one outstanding request per worker."""
import argparse
import asyncio
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import json
import resource
from time import perf_counter

from framework.app import PARSER
from search.benchmark import fixture, measure
from search.embeddings import load_model


def burst(model, body, docs, workers, requests=8):
    def run():
        row = asyncio.run(measure(model, body, docs, arrival=start))
        delay = row["wait_ms"]
        return dict(wait_ms=delay, private_ms=delay + row["private_ms"],
                    validated_ms=delay + row["searchable_ms"])

    results = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        start = perf_counter()
        pending = set()
        while len(results) < requests:
            while len(pending) < workers and len(results) + len(pending) < requests:
                pending.add(pool.submit(run))
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            results.extend(task.result() for task in done)
        elapsed = (perf_counter() - start) * 1000
    return dict(parser=PARSER, workers=workers, elapsed_ms=elapsed, requests=results,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workers", type=int, choices=(1, 2, 4))
    args = parser.parse_args()
    model = load_model()
    body, docs = fixture()
    asyncio.run(measure(model, body, docs))
    for _ in range(3):
        print(json.dumps(burst(model, body, docs, args.workers)))
