import unittest

from service.disconnect import run


class DisconnectTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_unprotected_interruptions_leave_files(self):
        rows = [row async for row in run()]
        self.assertEqual(len(rows), 24)
        for row in rows:
            expected = {"complete": 2, "disconnect": 1, "cancel": 2}[row["event"]]
            if row["cleanup"] and row["event"] != "complete":
                expected = 0
            self.assertEqual(len(row["new_file_bytes"]), expected, row)
