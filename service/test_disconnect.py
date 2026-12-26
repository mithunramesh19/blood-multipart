import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from starlette.datastructures import Headers

from service.disconnect import CleanupParser, run
from service.upload import DATA, HEADERS, PARSERS, SIZE, fixture, route_utils


class DisconnectTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_unprotected_interruptions_leave_files(self):
        rows = [row async for row in run()]
        self.assertEqual(len(rows), 24)
        for row in rows:
            expected = {"complete": 2, "disconnect": 1, "cancel": 2}[row["event"]]
            if row["cleanup"] and row["event"] != "complete":
                expected = 0
            self.assertEqual(len(row["new_file_bytes"]), expected, row)

    async def test_cancel_one_of_two_requests_sharing_a_directory(self):
        chunks, _ = fixture(DATA[:131329], 2, 4096)
        for parser in PARSERS.values():
            ready = [asyncio.Event(), asyncio.Event()]

            async def stream(i):
                for chunk in chunks[:-1]:
                    yield chunk
                ready[i].set()
                await asyncio.Future()

            with (tempfile.TemporaryDirectory() as root, patch.object(tempfile, "tempdir", root),
                  patch.object(route_utils, "MultipartParser", parser)):
                handlers = [CleanupParser(Headers(HEADERS), stream(i), max_file_size=SIZE)
                            for i in range(2)]
                async with asyncio.timeout(20), asyncio.TaskGroup() as group:
                    tasks = [group.create_task(handler.parse()) for handler in handlers]
                    await asyncio.gather(*(event.wait() for event in ready))
                    self.assertEqual(len(list(Path(root).iterdir())), 4)
                    for i, task in enumerate(tasks):
                        task.cancel()
                        with self.assertRaises(asyncio.CancelledError):
                            await task
                        self.assertTrue(all(f.closed for f in handlers[i]._files_to_close_on_error))
                        self.assertEqual(len(list(Path(root).iterdir())), 2 * (1 - i))
