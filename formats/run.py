"""Paired comparison using PR 13's verified HTTP batch client."""
import asyncio
import json
from pathlib import Path
import sys

from formats.workload import payload
from framework.run import batch, worker, SERVERS
from framework.protocol import CLIENTS

EXTENSIONS = ("csv", "docx", "jpg", "json", "parquet", "pdf", "png", "pptx")


async def main(root):
    workers = {name: worker(name) for name in SERVERS}
    if len({w["image"] for w in workers.values()}) != 1:
        raise ValueError("Mismatched server images")
    cases = {}
    for kib in (256, 2048):
        for ext in EXTENSIONS:
            case = payload(root / str(kib) / f"sample.{ext}")
            if abs(case[2]["size"] / (kib * 1024) - 1) > .05:
                raise ValueError("Fixture outside the 5% size window")
            cases[kib, ext] = case
    print(json.dumps({"workers": workers}), flush=True)
    for case in cases.values():
        for name in SERVERS:
            await batch(name, workers[name]["pid"], case, 1, 5)

    # Reverse both case order and parser order. Results from the two passes
    # stay separate so a change of winner remains visible.
    for visit in (1, 2):
        for kib, ext in (cases if visit == 1 else reversed(cases)):
            case = cases[kib, ext]
            for clients in CLIENTS:
                order = SERVERS if visit == 1 else reversed(SERVERS)
                for name in order:
                    row = await batch(name, workers[name]["pid"], case, clients, 100)
                    print(json.dumps(dict(visit=visit, kib=kib, format=ext,
                                          sha256=case[2]["sha256"], **row)), flush=True)
    if workers != {name: worker(name) for name in SERVERS}:
        raise RuntimeError("Workers changed during the run")
    print(json.dumps({"complete": True}))


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
