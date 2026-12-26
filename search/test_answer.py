import unittest

from formats.ingest import envelope
from search.answer import ask, check


class AnswerTests(unittest.IsolatedAsyncioTestCase):
    def test_wrong_answer_is_a_miss_but_bad_citation_fails(self):
        docs = ["In Paris today", "In Rome"]
        case = dict(doc=0, gold=[(3, "Paris")])
        hits = [(0, 3, "Paris today"), (1, 0, "In Rome")]
        self.assertTrue(check(docs, case, hits, (0, 3, "Paris")))
        self.assertFalse(check(docs, case, hits, (1, 3, "Rome")))
        for invalid in ((0, 0, "In"), (0, 3, "London"), (1, 3, "")):
            with self.assertRaises(ValueError):
                check(docs, case, hits, invalid)

    async def test_truncated_upload_never_answers(self):
        docs = ["hello", "world"]
        body = b"".join(envelope(*docs))
        with self.assertRaises(ValueError):
            await ask("python", body[:-8], docs, {}, None)
