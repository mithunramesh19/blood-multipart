#!/bin/sh
# Run from repository root after installing the search and database requirements.
set -eu
python -m unittest search.test_dbbench
python -m search.dbbench --smoke
