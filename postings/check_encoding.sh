#!/bin/sh
set -eu
sh postings/build.sh
python -m unittest postings.test_encoder postings.test_index
python -m postings.encode_bench --smoke
