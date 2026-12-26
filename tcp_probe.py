"""Isolate Nagle's algorithm on a single loopback client with 64 KiB reads."""
import asyncio
import contextlib
import json
import math
import os
import statistics

import loadtest


async def probe():
    request = loadtest.fixture("one", 65536)
    trials = []
    with contextlib.ExitStack() as stack:
        src = stack.enter_context(os.fdopen(os.memfd_create("probe"), "w+b"))
        src.write(request)
        src.flush()
        pools = {name: stack.enter_context(loadtest.pool(name, 65536))
                 for name in ("blood", "python")}
        for addr, _ in pools.values():
            await loadtest.traffic(addr, src, 8, 24)
        # Balance both engine order and which socket setting goes first.
        for i in range(8):
            for name in (list(pools) if i % 2 else reversed(pools)):
                addr, _ = pools[name]
                for enabled in ((False, True) if i % 4 < 2 else (True, False)):
                    elapsed, samples = await loadtest.traffic(addr, src, 1, 200, nodelay=enabled)
                    trials.append(dict(engine=name, round=i+1, nodelay=enabled,
                                       seconds=elapsed, latencyMs=samples))
    rows = []
    for name in pools:
        for enabled in (False, True):
            group = [t for t in trials if t["engine"] == name and t["nodelay"] == enabled]
            times = sorted(v for t in group for v in t["latencyMs"])
            rows.append(dict(engine=name, nodelay=enabled, requests=len(times),
                             over40ms=sum(t >= 40 for t in times),
                             p50ms=statistics.median(times),
                             p99ms=times[math.ceil(.99*len(times))-1],
                             mibps=len(times)/sum(t["seconds"] for t in group)))
    return dict(rows=rows, trials=trials)


if __name__ == "__main__":
    print(json.dumps(asyncio.run(probe())))
