"""Cut one upload short at every possible byte and see what FastAPI's form route says.

    PARSER=python python bench/fastapi/cutoff.py
    PARSER=blood  python bench/fastapi/cutoff.py

The request is otherwise valid: its length header matches the shortened body, as
when a client or proxy truncates a file before sending. (If the connection itself
drops, the server notices with either parser.)
"""
import asyncio
import json
from collections import Counter

import httpx

from app import PARSER, app
from run import BOUNDARY, binary, multipart


async def main():
    body, expected = multipart([(f"photo-{i}.jpg", binary(200, i)) for i in range(3)])
    seen, example = Counter(), {}
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for cut in range(len(body) + 1):
            reply = await client.post("/form/hash", content=body[:cut], headers={
                "Content-Type": "multipart/form-data; boundary=" + BOUNDARY.decode()})
            if reply.status_code != 200:
                outcome = f"{reply.status_code} rejected"
            else:
                parts = reply.json()
                missing = len(expected) - len(parts)
                damaged = parts != expected[:len(parts)]
                outcome = "200 complete" if parts == expected else (
                    f"200 with {missing} of 3 files missing" + (", one damaged" if damaged else ""))
            seen[outcome] += 1
            example.setdefault(outcome, cut)
    print(json.dumps({"parser": PARSER, "body_bytes": len(body), "cuts": len(body) + 1,
                      "outcomes": dict(sorted(seen.items())), "first_cut_at": example}, indent=2))


asyncio.run(main())
