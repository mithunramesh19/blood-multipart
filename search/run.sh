#!/bin/sh
set -eu
export OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
for parser in python blood blood python python blood blood python; do
    PARSER=$parser python -m search.benchmark
done
