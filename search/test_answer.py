import unittest

from formats.ingest import envelope
from search.answer import ask, validate_citation


class AnswerTests(unittest.IsolatedAsyncioTestCase):
    def test_wrong_answer_is_a_miss_but_bad_citation_fails(self):
        docs = ["In Paris today", "In Rome"]
        hits = [(0, 3, "Paris today"), (1, 0, "In Rome")]
        validate_citation(docs, hits, (0, 3, "Paris"))
        validate_citation(docs, hits, (1, 3, "Rome"))
        for invalid in ((0, 0, "In"), (0, 3, "London"), (1, 3, "")):
            with self.assertRaises(ValueError):
                validate_citation(docs, hits, invalid)

    async def test_truncated_upload_never_answers(self):
        docs = ["hello", "world"]
        body = b"".join(envelope(*docs))
        for parser in ("python", "blood"):
            with self.assertRaises(ValueError):
                await ask(parser, body[:-8], docs, {}, None)

    async def test_model_answer_is_identical_on_both_uploads(self):
        from search.reader import Reader
        reader = Reader()
        docs = ["The capital of France is Paris.", "Other cities include London."]
        body = b"".join(envelope(*docs))
        case = dict(id="demo", question="What is the capital of France?", doc=0, gold=[(25, "Paris")])
        for parser in ("python", "blood"):
            result = await ask(parser, body, docs, case, reader)
            self.assertTrue(result["correct"])
