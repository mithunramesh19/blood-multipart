"""SQuAD 2.0 negatives are labeled against their source paragraph only.

Run search/squad.sh, pipeline/unseen.sh and pipeline/no_answer.sh first.
The dev set contains only 35 titles. The 13 lowest title hashes contribute
a second paragraph. Preserve article order and rank candidates by hashed ID.
"""
import json
import os
from hashlib import sha256
from pathlib import Path

from search.heldout import corpus


def _digest(text):
    return sha256(text.encode()).digest()


def _load():
    root = Path(os.environ["QA_DIR"])
    articles = json.loads((root / "dev-v2.0.json").read_bytes())["data"]
    titles = {article["title"] for article in articles}
    if len(articles) != 35 or len(titles) != 35:
        raise ValueError("Expected 35 distinct SQuAD 2.0 titles")
    extra = set(sorted(titles, key=_digest)[:13])
    docs, dev = corpus(sample=slice(None))
    wiki = json.loads((root / "new-wiki.json").read_bytes())["data"]
    seen_ids, seen_questions = set(), set()

    def register(q):
        text = " ".join(q["question"].casefold().split())
        fresh = q["id"] not in seen_ids and text not in seen_questions
        seen_ids.add(q["id"])
        seen_questions.add(text)
        return fresh

    for case in dev:
        register(case)
    for article in wiki + articles:
        for p in article["paragraphs"]:
            for q in p["qas"]:
                if not q.get("is_impossible"):
                    register(q)

    cases, sources = [], {}
    for article in articles:
        candidates = [(q, p["context"]) for p in article["paragraphs"]
                      for q in p["qas"] if q["is_impossible"] and not q["answers"]]
        contexts = set()
        needed = 2 if article["title"] in extra else 1
        for q, context in sorted(candidates, key=lambda pair: _digest(pair[0]["id"])):
            if context in contexts or not register(q):
                continue
            if sum(doc.count(context) for doc in docs) != 1:
                raise ValueError("Expected one unchanged source passage in SQuAD 1.1")
            doc = next(i for i, text in enumerate(docs) if context in text)
            sources[q["id"]] = doc, docs[doc].index(context), context
            cases.append({"id": q["id"], "question": q["question"], "doc": -1,
                          "gold": [], "fold": "test"})
            contexts.add(context)
            if len(contexts) == needed:
                break
        else:
            raise ValueError("Insufficient disjoint impossible questions")
    return docs, cases, sources


def impossible():
    """Return the unchanged SQuAD 1.1 volumes and 48 paragraph-level negatives."""
    docs, cases, _ = _load()
    return docs, cases


def source_passages():
    """Map each case ID to its original (document, character offset, paragraph)."""
    return _load()[2]
