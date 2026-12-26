"""Inspect one actual answer and its exact source citation locally."""
import argparse
import asyncio
import json

from formats.ingest import envelope
from search.answer import ask, PARSERS
from search.heldout import corpus
from search.reader import Reader


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parser", choices=PARSERS)
    parser.add_argument("question_id")
    parser.add_argument("--blood-split", action="store_true")
    args = parser.parse_args()
    if args.blood_split:
        from search.blood_split import split
    else:
        from search.heldout import split
    docs, cases = corpus()
    case = next((c for c in cases if c["id"] == args.question_id), None)
    if case is None:
        parser.error("Use an ID from search/test.jsonl or search/dev.jsonl")
    result = await ask(args.parser, b"".join(envelope(*docs)), docs, case, Reader(), splitter=split)
    text = docs[result["doc"]]
    start = result["offset"]
    end = start + result["length"]
    title = text[:start].split("# ")[-1].splitlines()[0]
    print(json.dumps(dict(question=case["question"], answer=text[start:end],
                          article=title, splitter=split.__module__, **result), ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
