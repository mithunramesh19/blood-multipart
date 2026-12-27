"""Time a verified Gradio upload through a separate HTTP retrieval worker."""
import argparse
import asyncio
from contextlib import redirect_stdout
from itertools import chain, product
import json
from math import isfinite
import os
from pathlib import Path
from statistics import median
import sys
import tempfile
from time import perf_counter
from unittest.mock import patch

from search.heldout import corpus

ARMS = list(product(("python", "blood"), repeat=2))
TIMES = ("upload_ms", "split_ms", "index_ms", "query_ms", "reader_ms")


def cited(docs, case, doc, offset, answer):
    if (type(doc) is not int or type(offset) is not int or not 0 <= doc < len(docs)
            or offset < 0 or not isinstance(answer, str) or not answer
            or not docs[doc].startswith(answer, offset)):
        raise ValueError("Citation does not resolve inside the uploaded document")
    return doc == case["doc"] and (offset, answer) in case["gold"]


def matrix(cases):
    for i, case in enumerate(cases):
        k = i % len(ARMS)
        for parser, splitter in ARMS[k:] + ARMS[:k]:
            yield case, parser, splitter


async def run(worker, docs, cases, warmup=None):
    from service.upload import gr, httpx, multipart, upload

    chunks, expected = multipart([doc.encode() for doc in docs], 65536)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        with patch.dict(os.environ, GRADIO_TEMP_DIR=str(root)), gr.Blocks(analytics_enabled=False) as app:
            pass
        app.max_file_size = max(map(len, expected.values()))
        transport = httpx.ASGITransport(app=app.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://local") as client, \
                httpx.AsyncClient(base_url=worker, timeout=60, trust_env=False) as remote:
            async with asyncio.timeout(90):
                while True:
                    try:
                        if (await remote.get("/ready")).is_success:
                            break
                    except httpx.TransportError:
                        pass
                    await asyncio.sleep(1)
            # One private interpreter, one Gradio request at a time.
            with patch.object(tempfile, "tempdir", str(root)):
                warm = matrix([warmup]) if warmup else ()
                for case, parser, splitter in chain(warm, matrix(cases)):
                    received = []
                    start = perf_counter()
                    upload_ms = await upload(client, root, parser, chunks, expected, received=received)
                    texts = [data.decode() for data in received]
                    response = await remote.post("/answer", json=dict(
                        docs=texts, question=case["question"], splitter=splitter))
                    response.raise_for_status()
                    result = response.json()
                    correct = cited(texts, case, result["doc"], result["offset"], result["answer"])
                    elapsed = (perf_counter() - start) * 1000
                    if case is not warmup:
                        yield dict(**result, parser=parser, splitter=splitter, id=case["id"],
                                   upload_ms=upload_ms, total_ms=elapsed, correct=correct)


def report(rows, docs, cases):
    by_arm = {arm: [] for arm in ARMS}
    predictions = {}
    for row, (case, parser, splitter) in zip(rows, matrix(cases), strict=True):
        if (row["id"], row["parser"], row["splitter"]) != (case["id"], parser, splitter):
            raise ValueError("Unexpected arm or question")
        prediction = row["doc"], row["offset"], row["answer"]
        correct = cited(docs, case, *prediction)
        if row["correct"] is not correct:
            raise ValueError("Incorrect label")
        key = prediction, row["passages"]
        if predictions.setdefault(case["id"], key) != key:
            raise ValueError("Citation or passage count changed across arms")
        for field in (*TIMES, "total_ms", "cpu_ms", "peak_rss_kib", "passages", "minor_faults"):
            value = row[field]
            if type(value) not in (int, float) or not isfinite(value) or value < 0:
                raise ValueError(f"Invalid {field}")
        if type(row["passages"]) is not int or row["passages"] <= 0:
            raise ValueError("Expected indexed passages")
        if row["total_ms"] <= 0 or sum(row[k] for k in TIMES) > row["total_ms"] + 0.01:
            raise ValueError("Stages exceed the request clock")
        by_arm[parser, splitter].append(row)
    print("parser splitter exact all", *TIMES, "cpu_ms peak_rss_kib minor_faults success_ms")
    for (parser, splitter), group in by_arm.items():
        good = [r["total_ms"] for r in group if r["correct"]]
        print(parser, splitter, len(good), len(group),
              *(round(median(r[k] for r in group), 2)
                for k in (*TIMES, "cpu_ms", "peak_rss_kib", "minor_faults")),
              round(median(good), 2) if good else "-")
    for i, j in [(0, 1), (0, 2), (0, 3), (1, 3), (2, 3)]:
        control, candidate = ARMS[i], ARMS[j]
        pairs = [(a["total_ms"], b["total_ms"]) for a, b in zip(by_arm[control], by_arm[candidate])
                 if a["correct"] and b["correct"]]
        if pairs:
            print(control, "to", candidate, "wins", sum(b < a for a, b in pairs), "of", len(pairs),
                  "median paired speedup", round(median(a/b for a, b in pairs), 3))


async def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--worker", default="http://127.0.0.1:8080")
    cli.add_argument("--smoke", action="store_true")
    cli.add_argument("--report", action="store_true")
    args = cli.parse_args()
    docs, cohort = corpus(sample=slice(1))
    cases = [c for c in cohort if c["fold"] == "test"]
    if args.smoke:
        cases = cases[5:6]  # Known exact answer from #29, no timing inference.
    if args.report:
        rows = list(map(json.loads, sys.stdin))
    else:
        dev = None if args.smoke else cohort[0]
        rows = [r async for r in run(args.worker, docs, cases, dev)]
    with redirect_stdout(sys.stdout if args.report else sys.stderr):
        report(rows, docs, cases)
    if args.smoke and not all(r["correct"] for r in rows):
        raise ValueError("Smoke question missed its exact citation")
    if not args.report:
        for row in rows:
            print(json.dumps(row))


if __name__ == "__main__":
    asyncio.run(main())
