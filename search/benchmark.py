"""Time verified retrieval before and after the multipart closing boundary."""
import asyncio
import json
from time import perf_counter

from formats.ingest import envelope, ingest
from framework.app import PARSER
from framework.protocol import SIZES
from search.embeddings import load_model
from search.index import Index

NAMES = ("notes.md", "data.json")
QUERIES = ("feline pets", "automotive maintenance")
TARGETS = ("cats kittens whiskers paws " * 32, "engine motor oil tires " * 32)


def fixture():
    # Each 1 KiB block contains exactly one 128-word passage. Put the
    # relevant passage last so indexing just a prefix cannot pass.
    def document(blocks, target):
        filler = "".join((f"rain farm soil crop {i} wind sun seeds " * 16).ljust(1024)
                         for i in range(blocks - 1))
        return filler + target.ljust(1024)

    small, large = SIZES
    docs = (document(small // 1024, TARGETS[0]),
            document(large // 1024, TARGETS[1])[:-len('{"text": ""}')])
    return b"".join(envelope(*docs)), docs


async def measure(model, body, docs, *, arrival=None):
    index = Index(model)
    stages = []
    query_ms = 0
    sent = count = 0
    first_bytes = first_hit = None

    async def stream():
        nonlocal sent
        for pos in range(0, len(body), 65536):
            chunk = body[pos:pos + 65536]
            sent += len(chunk)
            yield chunk

    def verify_hit(i):
        nonlocal query_ms
        expected = (NAMES[i], SIZES[i] - 1024, TARGETS[i].strip())
        before = perf_counter()
        if index.search(QUERIES[i]) != expected:
            raise ValueError("Incorrect top passage")
        query_ms += (perf_counter() - before) * 1000

    async def consume(text):
        nonlocal count, first_bytes, first_hit
        if text != docs[count]:
            raise ValueError("Extraction mismatch")
        stages.append(index.add(NAMES[count], text))
        if count == 0:
            verify_hit(0)
            first_hit = perf_counter()
            first_bytes = sent
        count += 1

    start = perf_counter()
    part = await ingest(stream(), consume)
    if count != 2 or first_bytes >= len(body):
        raise ValueError("Expected a private hit before the second document finished")
    verify_hit(0)
    searchable = perf_counter()
    timed_queries = query_ms
    verify_hit(1)
    total = (searchable - start) * 1000
    other = total - timed_queries - sum(stage[k] for stage in stages
                                       for k in ("chunk_ms", "embed_ms", "index_ms"))
    if other < 0 or [stage["passages"] for stage in stages] != [256, 2048]:
        raise ValueError("Invalid stage measurements")
    return dict(wait_ms=0 if arrival is None else (start - arrival) * 1000,
                parser=PARSER, first_bytes=first_bytes, body_bytes=len(body),
                part_ms=(part - start) * 1000, private_ms=(first_hit - start) * 1000,
                searchable_ms=total, stages=stages, query_ms=timed_queries, other_ms=other)


async def main():
    model = load_model()
    body, docs = fixture()
    await measure(model, body, docs)
    for _ in range(5):
        print(json.dumps(await measure(model, body, docs)))


if __name__ == "__main__":
    asyncio.run(main())
