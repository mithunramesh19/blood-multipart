"""Publish two comparison indexes once, then alternate full-body and ID requests."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import tempfile
from time import perf_counter, time_ns
from unittest.mock import patch

from blood_ingest import parser
from blood_ingest.client import SnapshotClient
from pipeline.gateway import cited
from pipeline.unseen import cohort

ENGINES = ("python", "blood")


class MeasuredClient(SnapshotClient):
    """Observe the exact JSON body handed to the SDK's HTTP transport."""
    def _send(self, path, body):
        self.request_bytes = len(body)
        self.result = super()._send(path, body)
        return self.result

    def resend(self, docs, engine, question):
        result = self._post("/answer", dict(docs=docs, splitter=engine, question=question))
        result["snapshot_id"] = result.pop("key")
        return result


def schedule(phase, producer, cases):
    if phase == "publish":
        if producer != 0:
            raise ValueError("Only producer zero publishes")
        for engine in ENGINES:
            yield "publish", engine, None
        return
    arms = [(mode, e) for mode in ("id", "resend") for e in ENGINES]
    for i, case in enumerate(cases[producer::2]):
        k = (i + producer) % len(arms)
        order = arms[k:] + arms[:k]
        if phase == "restarted":
            order.reverse()
        for mode, engine in order:
            yield mode, engine, case


async def produce(phase, producer, worker):
    from service.upload import PARSERS, gr, httpx, multipart, upload

    docs, cases = cohort()
    keys = {} if phase == "publish" else {e: os.environ[e.upper()+"_ID"] for e in ENGINES}
    chunks, expected = multipart([doc.encode() for doc in docs], 65536)
    raw_size = sum(map(len, expected.values()))
    remote = MeasuredClient(worker)
    async with httpx.AsyncClient(base_url=worker, timeout=5, trust_env=False) as probe:
        async with asyncio.timeout(90):
            while True:
                try:
                    if (await probe.get("/ready")).is_success:
                        break
                except httpx.TransportError:
                    pass
                await asyncio.sleep(1)

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        with patch.dict(os.environ, GRADIO_TEMP_DIR=str(root)), gr.Blocks(analytics_enabled=False) as app:
            pass
        app.max_file_size = max(map(len, expected.values()))
        transport = httpx.ASGITransport(app=app.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://local") as client:
            # Each producer issues a single request at a time to its dedicated reader.
            with patch.object(tempfile, "tempdir", str(root)), \
                    patch.dict(PARSERS, {e: parser(e) for e in ENGINES}):
                for mode, engine, case in schedule(phase, producer, cases):
                    ms = 0
                    stamp, start = time_ns(), perf_counter()
                    if mode == "id":
                        result = remote.query(keys[engine], case["question"])
                    else:
                        received = []
                        ms = await upload(client, root, engine, chunks, expected, received=received)
                        texts = [data.decode() for data in received]
                        if mode == "publish":
                            keys[engine] = remote.publish(texts, splitter=engine)
                            result = remote.result
                        else:
                            result = remote.resend(texts, engine, case["question"])
                    if result["snapshot_id"] != keys[engine]:
                        raise ValueError("Reader returned a different snapshot")
                    if case:
                        result.update(id=case["id"], correct=cited(
                            docs, case, result["doc"], result["offset"], result["answer"]))
                    yield dict(**result, mode=mode, engine=engine, producer=producer,
                               phase="cold" if not case else phase,
                               started_ns=stamp, total_ms=(perf_counter()-start)*1000,
                               upload_ms=ms, upload_bytes=0 if mode == "id" else raw_size,
                               request_bytes=remote.request_bytes)


async def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--phase", required=True, choices=["publish", "cold", "restarted"])
    cli.add_argument("--worker")
    args = cli.parse_args()
    producer = int(os.environ["JOB_COMPLETION_INDEX"])
    if producer not in (0, 1):
        cli.error("Expected two producer ordinals")
    worker = args.worker or f"http://shelf-{producer}.shelf:8080"
    async for row in produce(args.phase, producer, worker):
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
