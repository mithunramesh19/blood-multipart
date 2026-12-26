"""Cross parser and splitter choices while keeping the reader fixed."""
import asyncio
import json

from formats.ingest import envelope
from search.answer import ask
from search.blood_split import split as native_split
from search.heldout import corpus, split
from search.reader import Reader


async def main():
    docs, cases = corpus()
    for doc in docs:
        if list(native_split(doc, 128, 32, True)) != list(split(doc, 128, 32, True)):
            raise ValueError("Changed passage boundaries")
    body = b"".join(envelope(*docs))
    reader = Reader()
    questions = [c for c in cases if c["fold"] == "test"][::4]
    arms = [("python", "python"), ("blood", "python"),
            ("python", "blood"), ("blood", "blood")]
    scanners = {"python": split, "blood": native_split}
    for parser, scanner in arms:
        await ask(parser, body, docs, cases[0], reader, splitter=scanners[scanner])
    predictions = {}
    for pass_no in (1, 2):
        for i in (range(24) if pass_no == 1 else reversed(range(24))):
            case = questions[i]
            order = arms[i % 4:] + arms[:i % 4]
            for parser, scanner in (order if pass_no == 1 else reversed(order)):
                row = await ask(parser, body, docs, case, reader, splitter=scanners[scanner])
                span = row["doc"], row["offset"], row["length"]
                if predictions.setdefault(case["id"], span) != span:
                    raise ValueError("Prediction changed")
                print(json.dumps(dict(pass_no=pass_no, scanner=scanner, **row)), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
