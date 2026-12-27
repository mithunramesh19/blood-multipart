"""SQuAD 1.1 dev articles in two Markdown volumes. Offsets are characters."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from .chunks import passages

SPLITS = {"fixed": (0, False), "overlap": (32, False),
          "heading": (0, True), "both": (32, True)}


def corpus(*, sample=slice(4)):
    data = json.loads((Path(os.environ["QA_DIR"]) / "dev.json").read_bytes())["data"]
    return volumes(data, sample)


def volumes(data, sample):
    docs = ["", ""]
    cases = []
    for i, article in enumerate(data):
        doc = i // 24
        docs[doc] += "# " + article["title"].replace("_", " ") + "\n\n"
        candidates = []
        for paragraph in article["paragraphs"]:
            start = len(docs[doc])
            docs[doc] += paragraph["context"] + "\n\n"
            for qa in paragraph["qas"]:
                gold = [(start + a["answer_start"], a["text"]) for a in qa["answers"]]
                candidates.append(dict(id=qa["id"], question=qa["question"], doc=doc,
                                       fold="test" if i % 2 else "dev", gold=gold))
        candidates.sort(key=lambda c: sha256(c["id"].encode()).digest())
        cases.extend(candidates[sample])
    return docs, cases


def split(text, words=128, overlap=0, headings=False):
    if not 0 <= overlap < words:
        raise ValueError("Overlap must be smaller than the window")
    starts = [0]
    if headings:
        starts.extend(m.start() for m in re.finditer(r"^#{1,6}[ \t]+", text, re.M) if m.start())
    starts.append(len(text))
    for left, right in zip(starts, starts[1:]):
        section = text[left:right]
        if not overlap:
            for a, b in passages(section, words):
                yield left + a, left + b
            continue
        spans = [m.span() for m in re.finditer(r"\S+", section)]
        for i in range(0, len(spans), words - overlap):
            end = min(i + words, len(spans))
            yield left + spans[i][0], left + spans[end - 1][1]
            if end == len(spans):
                break
