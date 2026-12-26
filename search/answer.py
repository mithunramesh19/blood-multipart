"""One question per complete upload. Gold labels are only used after prediction."""
import asyncio
from contextlib import closing
import json
from time import perf_counter
from unittest.mock import patch

import python_multipart
from starlette import formparsers

from formats.ingest import envelope, ingest
from native import MultipartParser
from search.heldout import corpus, split
from search.ranking import Ranking
from search.reader import Reader

PARSERS = {"python": python_multipart.MultipartParser, "blood": MultipartParser}


def validate_citation(docs, hits, prediction):
    doc, start, text = prediction
    if (not text or not 0 <= doc < len(docs) or start < 0 or
            not docs[doc].startswith(text, start) or
            not any(d == doc and start >= a and passage.startswith(text, start - a)
                    for d, a, passage in hits)):
        raise ValueError("Citation does not resolve inside a retrieved passage")



async def ask(parser, body, docs, case, reader, *, splitter=split):
    async def chunks():
        for pos in range(0, len(body), 65536):
            yield body[pos:pos + 65536]

    received = []

    async def consume(text):
        received.append(text)

    # Single request at a time in this private benchmark interpreter.
    with patch.object(formparsers.multipart, "MultipartParser", PARSERS[parser]):
        start = perf_counter()
        await ingest(chunks(), consume)
        if received != docs:
            raise ValueError("Changed upload")
        uploaded = perf_counter()
    with closing(Ranking(received, "both", splitter=splitter)) as index:
        hits = index.results(case["question"])["bm25"]
    retrieved = perf_counter()
    prediction = reader.answer(case["question"], hits)
    if prediction is None:
        raise ValueError("No reader output")
    validate_citation(received, hits, prediction)
    end = perf_counter()
    doc, offset, text = prediction
    correct = doc == case["doc"] and (offset, text) in case["gold"]
    return dict(parser=parser, id=case["id"], doc=doc, offset=offset, length=len(text),
                correct=correct, upload_ms=(uploaded - start) * 1000, index_ms=(retrieved - uploaded) * 1000,
                reader_ms=(end - retrieved) * 1000, total_ms=(end - start) * 1000)


async def main():
    docs, cases = corpus()
    body = b"".join(envelope(*docs))
    reader = Reader()
    questions = [c for c in cases if c["fold"] == "test"][::4]
    for parser in PARSERS:
        await ask(parser, body, docs, cases[0], reader)
    for pass_no, order in enumerate((questions, questions[::-1]), 1):
        for case in order:
            pair = [await ask(p, body, docs, case, reader)
                    for p in (list(PARSERS) if pass_no == 1 else list(reversed(PARSERS)))]
            for row in pair:
                print(json.dumps(dict(pass_no=pass_no, **row)), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
