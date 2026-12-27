#!/bin/sh
set -eu
sh postings/build.sh
python -m unittest postings.test_index
python -m postings.bench --smoke
python -m unittest postings.test_candidates
python -m postings.candidates --smoke > /dev/null
python -m unittest postings.test_rare
python -m postings.rare --smoke > /dev/null
python -m unittest postings.test_bm25
python -m postings.rank_bench --smoke > /dev/null
