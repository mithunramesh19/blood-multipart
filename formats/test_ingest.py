import asyncio
import unittest

from formats.ingest import ingest, envelope


class IngestionTests(unittest.IsolatedAsyncioTestCase):
    async def test_slow_consumer_blocks_next_read(self):
        started = asyncio.Event()
        resume = asyncio.Event()
        texts = []

        async def consume(text):
            texts.append(text)
            started.set()
            await resume.wait()

        async def chunks():
            first, second = envelope("café", "雪")
            for byte in first:
                yield bytes([byte])
            self.assertTrue(resume.is_set())
            yield second

        task = asyncio.create_task(ingest(chunks(), consume))
        await asyncio.wait_for(started.wait(), 2)
        resume.set()
        await task
        self.assertEqual(texts, ["café", "雪"])

    async def test_truncated_request_never_completes(self):
        async def chunks():
            yield envelope("one", "two")[0]

        with self.assertRaises(ValueError):
            await ingest(chunks(), lambda text: asyncio.sleep(0))

    async def test_cancelled_consumer_stops_input(self):
        async def chunks():
            yield envelope("one", "two")[0]
            self.fail("Read past cancellation")

        async def cancel(text):
            raise asyncio.CancelledError

        with self.assertRaises(asyncio.CancelledError):
            await ingest(chunks(), cancel)

    async def test_budget_rejects_oversize_input(self):
        async def chunks():
            yield bytes(3 * 1024**2 + 1)

        with self.assertRaisesRegex(ValueError, "budget"):
            await ingest(chunks(), self.fail)
