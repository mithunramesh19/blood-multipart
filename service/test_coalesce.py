import unittest

from service.coalesce import grouped, run


def source(*pieces):
    items = iter(pieces)

    async def receive():
        message = next(items)
        if message is None:
            return {"type": "http.disconnect"}
        return {"type": "http.request", "body": message, "more_body": bool(message)}

    return receive


class GroupingTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_partial_and_large_inputs(self):
        read = grouped(source(b"ab", b"cd", b"x", b"12345", b"z", b""), limit=4)
        self.assertEqual((await read())["body"], b"abcd")
        self.assertEqual((await read())["body"], b"x")
        self.assertEqual((await read())["body"], b"12345")
        self.assertEqual(await read(), {"type": "http.request", "body": b"z", "more_body": False})

    async def test_disconnect_discards_pending_bytes(self):
        read = grouped(source(b"abcd", b"xyz", None), limit=4)
        self.assertEqual((await read())["body"], b"abcd")
        self.assertEqual(await read(), {"type": "http.disconnect"})

    async def test_both_paths_upload_and_enforce_size(self):
        rows = [row async for row in run(1)]
        self.assertEqual(len(rows), 12)
        self.assertEqual({(r["parser"], r["grouped"]) for r in rows},
                         {(p, g) for p in ("python", "blood") for g in (False, True)})
