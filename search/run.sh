#!/bin/sh
set -eu
export OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
case "${1:-forward}" in
    forward) set -- python blood blood python python blood blood python ;;
    reverse) set -- blood python python blood blood python python blood ;;
    *) exit 2 ;;
esac
for parser do
    PARSER=$parser python -m search.benchmark
done
