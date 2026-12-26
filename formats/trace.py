"""Serial FastAPI stage timings. Run python -m formats.trace CORPUS on the host.

Each docker exec starts a private interpreter. Instrumentation never touches the
live Uvicorn workers. HTTPX drives ASGI directly with fixed 64 KiB body chunks.
Wall times include timer overhead and thread scheduling, but exclude sockets.
Do not subtract these measurements from independent HTTP benchmark results.
"""
import asyncio
from base64 import b64decode, b64encode
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

CHUNK = 65536


async def probe():
    """Only called in a disposable container process, one request at a time."""
    import httpx
    from fastapi import routing
    from starlette import formparsers
    from starlette.datastructures import UploadFile
    from framework.app import PARSER, app
    from framework.protocol import verify

    if PARSER != sys.argv[2]:
        raise ValueError("Unexpected parser configuration")
    durations = Counter()

    def sync(method):
        def timed(*args, **kwargs):
            start = perf_counter_ns()
            value = method(*args, **kwargs)
            durations["parser"] += perf_counter_ns() - start
            if method.__name__ == "write":
                durations["parser_calls"] += 1
            return value
        return timed

    def asynchronous(stage, method):
        async def timed(*args, **kwargs):
            start = perf_counter_ns()
            value = await method(*args, **kwargs)
            durations[stage] += perf_counter_ns() - start
            if stage == "spool":
                durations["spool_calls"] += 1
                durations["rolled"] = args[0].file._rolled
            return value
        return timed

    # Starlette drains queued file writes after parser callbacks return.
    # Endpoint reads, hashing and response-dict creation share one timer.
    parser = formparsers.multipart.MultipartParser
    for name in ("__init__", "write", "finalize"):
        setattr(parser, name, sync(getattr(parser, name)))
    for name in ("write", "seek"):
        setattr(UploadFile, name, asynchronous("spool", getattr(UploadFile, name)))
    routing.run_endpoint_function = asynchronous("endpoint", routing.run_endpoint_function)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        for line in sys.stdin:
            item = json.loads(line)
            # Private interpreter only. Never change the Uvicorn process.
            formparsers.MultiPartParser.spool_max_size = item["threshold_mib"] * 1024**2
            expected = item["expected"]
            body = b64decode(item["body"])
            chunks = [body[i:i + CHUNK] for i in range(0, len(body), CHUNK)]

            async def stream():
                for chunk in chunks:
                    yield chunk

            for i in range(-2, 5):  # Two warmups before each visit.
                request = client.build_request("POST", "/upload", content=stream(),
                                               headers={"Content-Type": item["mime"]})
                durations.clear()
                start = perf_counter_ns()
                response = await client.send(request)
                total = perf_counter_ns() - start
                response.raise_for_status()
                verify(response.json(), expected, PARSER)
                if i < 0:
                    continue
                parts = {key + "_ms": durations[key] / 1e6 for key in ("parser", "spool", "endpoint")}
                other = total / 1e6 - sum(parts.values())
                if min(*parts.values(), other) <= 0:
                    raise RuntimeError("Missing or overlapping stage timers")
                print(json.dumps(dict(parser=PARSER, format=item["format"], kib=item["kib"],
                                      size=expected["size"], sha256=expected["sha256"],
                                      threshold_mib=item["threshold_mib"], round=int(sys.argv[3]) + i,
                                      total_ms=total / 1e6, other_ms=other, **parts,
                                      parser_calls=durations["parser_calls"], chunk_size=CHUNK,
                                      spool_calls=durations["spool_calls"], rolled=durations["rolled"])))


def trace(paths):
    from formats.workload import payload

    # Build once and send exactly the same bytes to both interpreters via stdin.
    records = []
    for path in paths:
        mime, body, expected = payload(path)
        kib = int(path.parent.name)
        for threshold in ((1, 4) if kib == 2048 else (1,)):
            records.append(json.dumps(dict(kib=kib, format=path.suffix[1:].lower(),
                                           threshold_mib=threshold, mime=mime,
                                           body=b64encode(body).decode(), expected=expected)))
    for service, start in (("python", 1), ("blood", 1), ("blood", 6), ("python", 6)):
        # Reverse the file and threshold sequence on the second visit.
        order = records if start == 1 else reversed(records)
        output = subprocess.check_output(
            ["docker", "compose", "-f", "framework/compose.yaml", "exec", "-T", service,
             "python", "-c", Path(__file__).read_text(), "--probe", service, str(start)],
            input="\n".join(order) + "\n", text=True,
        )
        rows = output.splitlines()
        if len(rows) != len(records) * 5:
            raise ValueError("Incomplete trace")
        yield from map(json.loads, rows)


if __name__ == "__main__":
    if sys.argv[1:] and sys.argv[1] == "--probe":
        asyncio.run(probe())
    else:
        paths = sorted(Path(sys.argv[1]).glob("*/sample.*"))
        if len(paths) != 16:
            raise SystemExit("Expected 16 files in CORPUS/{256,2048}/sample.*")
        for result in trace(paths):
            print(json.dumps(result))
