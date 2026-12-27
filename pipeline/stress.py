"""Two independent Gradio producers, each bursting into a private reader."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from time import perf_counter, time_ns
from unittest.mock import patch

from pipeline.gateway import cited
from pipeline.unseen import cohort


async def send(remote, docs, case, engine, upload_ms, start, started_ns):
    payload = dict(docs=docs, question=case["question"], splitter=engine)
    for retries in range(5):
        response = await remote.post("/answer", json=payload)
        if response.status_code != 429 or retries == 4:
            response.raise_for_status()
            break
        if response.headers.get("Retry-After") != "1":
            raise ValueError("Expected a one-second backoff")
        await asyncio.sleep(1)
    result = response.json()
    correct = cited(docs, case, result["doc"], result["offset"], result["answer"])
    return dict(**result, id=case["id"], engine=engine, retries=retries, correct=correct,
                started_ns=started_ns, upload_ms=upload_ms, total_ms=(perf_counter()-start)*1000)


async def produce(docs, cases, phase, producer, worker):
    from blood_ingest import parser
    from service.upload import PARSERS, gr, httpx, multipart, upload

    arms = ("python", "blood")
    parsers = {engine: parser(engine) for engine in arms}
    chunks, expected = multipart([doc.encode() for doc in docs], 65536)
    assigned = cases[producer::2]
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        with patch.dict(os.environ, GRADIO_TEMP_DIR=str(root)), gr.Blocks(analytics_enabled=False) as app:
            pass
        app.max_file_size = max(map(len, expected.values()))
        transport = httpx.ASGITransport(app=app.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://local") as client, \
                httpx.AsyncClient(base_url=worker, timeout=30, trust_env=False) as remote:
            async with asyncio.timeout(90):
                while True:
                    try:
                        if (await remote.get("/ready")).is_success:
                            break
                    except httpx.TransportError:
                        pass
                    await asyncio.sleep(1)
            with patch.object(tempfile, "tempdir", str(root)), patch.dict(PARSERS, parsers):
                for i in range(0, len(assigned), 2):
                    reverse = (i // 2 + (phase == "restarted")) % 2
                    for engine in (arms[::-1] if reverse else arms):
                        # The Gradio patch is process-wide. Serialize local uploads,
                        # then release both remote calls together, including wait in total.
                        batch = []
                        for case in assigned[i:i+2]:
                            received = []
                            stamp, start = time_ns(), perf_counter()
                            ms = await upload(client, root, engine, chunks, expected, received=received)
                            texts = [data.decode() for data in received]
                            batch.append((texts, case, engine, ms, start, stamp))
                        for row in await asyncio.gather(*(send(remote, *args) for args in batch)):
                            yield dict(**row, producer=producer, phase=phase)


async def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--report", action="store_true")
    mode.add_argument("--phase", choices=["cold", "restarted"])
    cli.add_argument("--worker")
    args = cli.parse_args()
    docs, cases = cohort()
    if args.report:
        from pipeline.stress_report import report
        with Path(__file__).with_name("unseen.jsonl").open() as f:
            baseline = list(map(json.loads, f))
        report(list(map(json.loads, sys.stdin)), docs, cases, baseline)
        return
    producer = int(os.environ["JOB_COMPLETION_INDEX"])
    if producer not in (0, 1):
        cli.error("Expected an indexed job with two producers")
    worker = args.worker or f"http://shelf-{producer}.shelf:8080"
    async for row in produce(docs, cases, args.phase, producer, worker):
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
