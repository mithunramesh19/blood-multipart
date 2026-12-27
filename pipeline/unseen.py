"""Replay a frozen SQuADShifts sample against the original HTTP worker."""
import argparse
import asyncio
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import sys

from pipeline.gateway import report, run
from search.heldout import volumes


def audit(old: list, new: list) -> None:
    def norm(text):
        return ' '.join(text.casefold().split())

    def keys(data):
        paragraphs = [p for a in data for p in a["paragraphs"]]
        return ({norm(a["title"].replace("_", " ")) for a in data},
                {norm(p["context"]) for p in paragraphs},
                {q["id"] for p in paragraphs for q in p["qas"]})

    if any(left & right for left, right in zip(keys(old), keys(new))):
        raise ValueError("Article, paragraph or question ID already in SQuAD dev")


def cohort(sample=slice(1)) -> tuple[list[str], list[dict]]:
    folder = Path(os.environ["QA_DIR"])
    old, new = [json.loads((folder / f).read_bytes())["data"]
                for f in ("dev.json", "new-wiki.json")]
    audit(old, new)
    return volumes(new, sample)


def additional():
    _, baseline = cohort()
    docs, cases = cohort(slice(1, 5))
    ids = {c["id"] for c in cases}
    if len(cases) != 192 or len(ids) != 192 or ids.intersection(c["id"] for c in baseline):
        raise ValueError("Invalid holdout")
    return docs, cases


async def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--worker", default="http://127.0.0.1:8080")
    cli.add_argument("--report", action="store_true")
    args = cli.parse_args()
    docs, cases = cohort()
    if args.report:
        report(map(json.loads, sys.stdin), docs, cases)
        return
    rows = [r async for r in run(args.worker, docs, cases)]
    with redirect_stdout(sys.stderr):
        report(rows, docs, cases)
    for row in rows:
        print(json.dumps(row))


if __name__ == "__main__":
    asyncio.run(main())
