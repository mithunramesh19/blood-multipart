import json
import os
import unittest
from collections import Counter
from hashlib import sha256
from pathlib import Path

from pipeline.unanswerable import impossible, source_passages
from search.heldout import corpus


class ImpossibleTests(unittest.TestCase):
    def test_frozen_disjoint_questions_and_source_offsets(self):
        docs, cases = impossible()
        self.assertEqual(docs, corpus()[0])
        sources = source_passages()
        ids = [case["id"] for case in cases]
        self.assertEqual(len(set(ids)), 48)
        self.assertEqual(set(ids), set(sources))
        self.assertEqual(len(set(sources.values())), 48)
        self.assertEqual(sha256("\n".join(ids).encode()).hexdigest(),
                         "3de23342c64c7976f4a13cb8ac1e005232269f10b41043ba272777b49692bf9f")

        prior_ids, prior_text, originals = set(), set(), {}
        for name in ("dev.json", "new-wiki.json", "dev-v2.0.json"):
            data = json.loads((Path(os.environ["QA_DIR"]) / name).read_bytes())["data"]
            for article in data:
                for p in article["paragraphs"]:
                    for q in p["qas"]:
                        if name == "dev-v2.0.json" and q["is_impossible"]:
                            originals[q["id"]] = article["title"], p["context"], q
                        else:
                            prior_ids.add(q["id"])
                            prior_text.add(" ".join(q["question"].casefold().split()))
        counts = Counter()
        for case in cases:
            key = case["id"]
            title, text, q = originals[key]
            counts[title] += 1
            self.assertEqual(q["answers"], [])
            self.assertEqual((case["doc"], case["gold"], case["question"]), (-1, [], q["question"]))
            self.assertNotIn(key, prior_ids)
            prompt = " ".join(case["question"].casefold().split())
            self.assertNotIn(prompt, prior_text)
            prior_text.add(prompt)
            doc, start, passage = sources[key]
            self.assertEqual(passage, text)
            self.assertTrue(docs[doc].startswith(text, start))
        self.assertEqual(Counter(counts.values()), {1: 22, 2: 13})
        expected = sorted(counts, key=lambda title: sha256(title.encode()).digest())[:13]
        self.assertEqual({title for title in counts if counts[title] == 2}, set(expected))
