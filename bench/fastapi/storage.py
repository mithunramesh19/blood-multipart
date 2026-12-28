"""Put a distance in front of local S3 storage: python bench/fastapi/storage.py 9200 9100 --delay-ms 20 --mib-s 100

Bytes going to storage arrive late and no faster than the given rate, on each
connection. This stands in for a storage service on another machine.
"""
import argparse
import asyncio
import time


async def pipe(reader, writer, delay, rate):
    """Deliver each read after the delay, no faster than the rate."""
    sent = asyncio.Queue(maxsize=64)

    async def receive():
        line_free = 0.0
        while data := await reader.read(64 * 1024):
            line_free = max(line_free, time.monotonic()) + (len(data) / rate if rate else 0)
            await sent.put((line_free + delay, data))
        await sent.put((0, b""))

    receiving = asyncio.create_task(receive())
    try:
        while True:
            due, data = await sent.get()
            if not data:
                break
            await asyncio.sleep(max(0, due - time.monotonic()))
            writer.write(data)
            await writer.drain()
    except ConnectionError:
        pass
    finally:
        receiving.cancel()
        writer.close()


async def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("listen", type=int)
    options.add_argument("target", type=int)
    options.add_argument("--delay-ms", type=float, default=20)
    options.add_argument("--mib-s", type=float, default=100)
    args = options.parse_args()

    async def connect(reader, writer):
        up_reader, up_writer = await asyncio.open_connection("127.0.0.1", args.target)
        await asyncio.gather(
            pipe(reader, up_writer, args.delay_ms / 1000, args.mib_s * 1024 * 1024),
            pipe(up_reader, writer, 0, 0))

    async with await asyncio.start_server(connect, "127.0.0.1", args.listen) as server:
        await server.serve_forever()


asyncio.run(main())
