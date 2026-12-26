"""Run one verified ASGI burst per Linux process."""
import argparse
import asyncio
import json
import resource
from time import perf_counter
from unittest.mock import patch

import httpx
from starlette.formparsers import MultiPartParser

from framework.app import PARSER, app
from framework.protocol import SIZES, fixture, verify
from framework.test_app import tracked_spools

MIB = 1024**2


async def burst(size, threshold_mib, clients):
    mime, body, expected = fixture(size)
    chunks = [body[i:i + 65536] for i in range(0, len(body), 65536)]
    del body

    async def stream():
        for chunk in chunks:
            await asyncio.sleep(0)  # Interleave even when every write stays in RAM.
            yield chunk

    limit = threshold_mib * MIB
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        requests = [client.build_request("POST", "/upload", content=stream(),
                                         headers={"Content-Type": mime}) for _ in range(clients)]
        with patch.object(MultiPartParser, "spool_max_size", limit), tracked_spools() as files:
            start = perf_counter()
            responses = await asyncio.gather(*(client.send(request) for request in requests))
            elapsed = perf_counter() - start
    for response in responses:
        response.raise_for_status()
        verify(response.json(), expected, PARSER)
    rolled = sum(file._rolled for file in files)
    if len(files) != clients or rolled != clients * (size > limit) or any(not f.closed for f in files):
        raise RuntimeError("Unexpected spool count, rollover or cleanup")
    return dict(parser=PARSER, clients=clients, size=size, bytes=size * clients,
                threshold_mib=threshold_mib, rolled=rolled, elapsed_ms=elapsed * 1000,
                peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("threshold_mib", type=int, choices=(1, 4))
    parser.add_argument("--size", type=int, choices=(*SIZES, MIB), default=SIZES[1])
    parser.add_argument("--clients", type=int, choices=(1, 2, 8), default=8)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 * MIB, 1024 * MIB))
    print(json.dumps(asyncio.run(burst(args.size, args.threshold_mib, args.clients))))
