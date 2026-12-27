"""Rerun the original adaptive reader experiment with a frozen threshold on new questions."""
import argparse
from contextlib import closing
import json
from statistics import median
import sys

from blood_ingest import Index, split
from pipeline.unseen import additional
from search.adaptive import margin, measure, passages, report, trial
from search.heldout import corpus
from search.ranking import Ranking
from search.reader import Reader


def scanner(text, words, overlap, headings):
    return split(text, engine="blood", words=words, overlap=overlap, headings=headings)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--report", action="store_true")
    args = cli.parse_args()
    old, original = corpus()
    dev = [c for c in original if c["fold"] == "dev"]
    with closing(Ranking(old, "both")) as index:
        threshold = median(margin(passages(index, c)[1]) for c in dev)
        if not args.report:
            reader = Reader()
            warm, _ = passages(index, dev[0])
            for k in (1, 3):
                measure(reader, old, dev[0], warm[:k])

    docs, cases = additional()
    with closing(Ranking(docs, "both", splitter=scanner)) as index:
        with Index(docs, splitter="python") as oracle, Index(docs, ranker="blood") as candidate:
            for case in cases:
                hits, _ = passages(index, case)
                if len(hits) != 3 or hits != oracle.search(case["question"]) or hits != candidate.search(case["question"]):
                    raise ValueError("Ordered top three changed")
        if args.report:
            report(docs, index, threshold, cases, map(json.loads, sys.stdin))
        else:
            trial(reader, docs, index, threshold, cases)


if __name__ == "__main__":
    main()
