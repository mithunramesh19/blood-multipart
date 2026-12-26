"""Loopback multipart streams. Each socket carries one request until EOF."""
import argparse
import asyncio
from contextlib import ExitStack
from hashlib import sha256
import json
import math
import socket
from statistics import median
import sys
from time import perf_counter

from python_multipart import MultipartParser as Python
from python_multipart.exceptions import MultipartParseError

from native import MultipartParser as Blood

PARSERS = {"python": Python, "blood": Blood}
CASES = ("fast", "uneven", "paced") * 2 + ("truncated", "cancelled")
BUFFERS = (32, 256)
BLOCK = 65536
HEADER = b'--batch\r\nContent-Disposition: form-data; name="file"; filename="file.bin"\r\n\r\n'
FIRST = bytes(range(256)) * 1024
SECOND = bytes(reversed(range(256))) * 8192
EXPECTED = [sha256(data).digest() for data in (FIRST, SECOND)]
PREFIX = HEADER + FIRST + b"\r\n" + HEADER
BODY = PREFIX + SECOND
WIRES = {"cancelled": PREFIX, "truncated": BODY}
COMPLETE = BODY + b"\r\n--batch--\r\n"


async def receive(factory, reader, delay, staged, ready, published):
    digest = sha256()
    ended = False

    def complete():
        nonlocal digest
        staged.append(digest.digest())
        digest = sha256()
        ready.set()

    def finish():
        nonlocal ended
        ended = True

    parser = factory(b"batch", {
        "on_part_data": lambda data, a, b: digest.update(memoryview(data)[a:b]),
        "on_part_end": complete,
        "on_end": finish,
    })
    try:
        while data := await reader.read(BLOCK):
            parser.write(data)
            if delay:
                await asyncio.sleep(delay / 1000)
        try:
            parser.finalize()
        except MultipartParseError:
            if ended:
                raise
            return "truncated"
        if not ended:
            return "truncated"
        if staged != EXPECTED:
            raise ValueError("Payload corruption")
        published.extend(staged)
        return "ok"
    finally:
        parser.close()


async def send(writer, case):
    wire = WIRES.get(case, COMPLETE)
    sizes = (1024, 32768, 4096) if case == "uneven" else (BLOCK,)
    pos = writes = 0
    drain = 0
    while pos < len(wire):
        chunk = wire[pos:pos + sizes[writes % len(sizes)]]
        writer.write(chunk)
        start = perf_counter()
        await writer.drain()
        drain += perf_counter() - start
        pos += len(chunk)
        writes += 1
        if case == "paced":
            await asyncio.sleep(0.001)
    if case != "cancelled":
        writer.write_eof()
    return drain * 1000


async def request(parser, delay, trial, slot, writer, reader):
    case = CASES[slot]
    staged, published = [], []
    ready = asyncio.Event()
    start = perf_counter()
    async with asyncio.TaskGroup() as group:
        sink = group.create_task(receive(PARSERS[parser], reader, delay, staged, ready, published))
        drain = await send(writer, case)
        if case == "cancelled":
            await ready.wait()
            sink.cancel()
    outcome = "cancelled" if sink.cancelled() else sink.result()
    if staged != EXPECTED[:len(staged)]:
        raise ValueError("Staged payload corruption")
    return dict(parser=parser, delay_ms=delay, trial=trial, slot=slot, case=case,
                outcome=outcome, staged=len(staged), published=bool(published),
                elapsed_ms=(perf_counter() - start) * 1000, drain_ms=drain)


def check(row, slot):
    case = CASES[slot]
    valid = case not in WIRES
    elapsed, drain = row["elapsed_ms"], row["drain_ms"]
    if (row["case"] != case or row["outcome"] != ("ok" if valid else case)
            or row["published"] is not valid or row["staged"] != (2 if valid else 1)
            or not math.isfinite(elapsed) or not 0 <= drain <= elapsed or elapsed <= 0):
        raise ValueError(f"Invalid stream result {row}")


async def burst(parser, delay, trial, snd_kib):
    peers = asyncio.Queue()
    async with asyncio.timeout(30), await asyncio.start_server(
            lambda r, w: peers.put_nowait((r, w)), "127.0.0.1", 0, limit=BLOCK) as server:
        with ExitStack() as stack:
            connections = []
            for slot in range(len(CASES)):
                _, writer = await asyncio.open_connection(*server.sockets[0].getsockname())
                stack.callback(writer.close)
                writer.get_extra_info("socket").setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, snd_kib * 1024)
                writer.transport.set_write_buffer_limits(high=BLOCK, low=BLOCK // 4)
                reader, peer = await peers.get()
                stack.callback(peer.close)
                connections.append((slot, writer, reader))
            async with asyncio.TaskGroup() as group:
                tasks = [group.create_task(request(parser, delay, trial, *args))
                         for args in connections]
            rows = [t.result() for t in tasks]
            for slot, row in enumerate(rows):
                row["snd_kib"] = snd_kib
                check(row, slot)
            return rows


async def run(rounds):
    for trial in range(rounds):
        for snd_kib in BUFFERS:
            for delay in (0, 1):
                order = list(PARSERS)
                if (trial + delay) % 2:
                    order.reverse()
                for parser in order:
                    for row in await burst(parser, delay, trial, snd_kib):
                        print(json.dumps(row), flush=True)


def report(rows):
    if len(rows) not in (64, 512):
        raise ValueError("Expected one smoke round or eight full rounds")
    expected = {(p, delay, t, s, b) for p in PARSERS for delay in (0, 1) for b in BUFFERS
                for t in range(len(rows) // 64) for s in range(len(CASES))}
    for r in rows:
        key = r["parser"], r["delay_ms"], r["trial"], r["slot"], r["snd_kib"]
        if key not in expected:
            raise ValueError("Unknown or repeated stream")
        expected.remove(key)
        check(r, r["slot"])
    print("snd_kib parser delay_ms successes p50_ms p95_ms median_drain_ms")
    for b in BUFFERS:
        for p in PARSERS:
            for delay in (0, 1):
                valid = [r for r in rows if r["parser"] == p and r["delay_ms"] == delay
                         and r["snd_kib"] == b and r["published"]]
                times = sorted(r["elapsed_ms"] for r in valid)
                print(b, p, delay, len(valid), round(median(times), 2),
                      round(times[math.ceil(.95 * len(times)) - 1], 2),
                      round(median(r["drain_ms"] for r in valid), 2))


if __name__ == "__main__":
    options = argparse.ArgumentParser(description=__doc__)
    mode = options.add_mutually_exclusive_group()
    mode.add_argument("--smoke", action="store_true")
    mode.add_argument("--report", action="store_true")
    args = options.parse_args()
    if args.report:
        report(list(map(json.loads, sys.stdin)))
    else:
        asyncio.run(run(1 if args.smoke else 8))
