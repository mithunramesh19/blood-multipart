#!/bin/sh
set -eu
sh postings/build.sh
python -m unittest postings.test_index
python -m postings.bench --smoke
