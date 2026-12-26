"""Offline experiment with two known parts in order, Markdown then JSON."""
import asyncio
from contextlib import aclosing
import json
from time import perf_counter

from starlette import formparsers
from framework.app import PARSER
from framework.protocol import SIZES


def envelope(markdown, text):
    return (
        b'--docs\r\nContent-Disposition: form-data; name="file"; filename="notes.md"\r\n\r\n'
        + markdown.encode() + b'\r\n--docs\r\n',
        b'Content-Disposition: form-data; name="file"; filename="data.json"\r\n\r\n'
        + json.dumps({"text": text}).encode() + b'\r\n--docs--\r\n',
    )


async def ingest(chunks, consume):
    """Consumer output stays provisional until the full request succeeds."""
    part = bytearray()
    ready = []
    ended = False
    count = total = 0
    first_part = None

    def data(buf, start, end):
        part.extend(buf[start:end])

    def complete():
        nonlocal count, first_part
        if not count:
            first_part = perf_counter()
        count += 1
        if count > 2:
            raise ValueError("Unexpected extra part")
        ready.append(bytes(part))
        part.clear()

    def finish():
        nonlocal ended
        ended = True

    parser = formparsers.multipart.MultipartParser(b"docs", {
        "on_part_data": data, "on_part_end": complete, "on_end": finish,
    })
    try:
        processed = 0
        async with aclosing(chunks):
            async for chunk in chunks:
                total += len(chunk)
                if total > 3 * 1024**2:
                    raise ValueError("Request exceeds demo budget")
                parser.write(chunk)
                for payload in ready:
                    text = payload.decode() if processed == 0 else json.loads(payload)["text"]
                    await consume(text)
                    processed += 1
                ready.clear()
        parser.finalize()
        if not ended or count != 2:
            raise ValueError("Incomplete document batch")
        return first_part
    finally:
        parser.close()


async def demo():
    small, large = SIZES
    expected = ("# " + "a" * (small - 2), "b" * (large - len('{"text": ""}')))
    body = b"".join(envelope(*expected))
    staged = []
    sent = 0

    async def chunks():
        nonlocal sent
        for offset in range(0, len(body), 65536):
            chunk = body[offset:offset + 65536]
            sent += len(chunk)
            yield chunk

    async def consume(text):
        staged.append((sent, perf_counter() - start, text == expected[len(staged)]))
        await asyncio.sleep(0.01)

    start = perf_counter()
    first_part = await ingest(chunks(), consume)
    if len(staged) != 2 or not all(match for _, _, match in staged):
        raise ValueError("Extraction mismatch")
    print(json.dumps(dict(parser=PARSER, first_text_bytes_sent=staged[0][0],
                          body_bytes=len(body), first_part_ms=(first_part - start) * 1000,
                          first_text_ms=staged[0][1] * 1000,
                          total_ms=(perf_counter() - start) * 1000)))


if __name__ == "__main__":
    asyncio.run(demo())
