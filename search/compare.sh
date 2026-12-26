#!/bin/sh
set -eu
export OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
for setting in python:1 blood:1 python:2 blood:2 python:4 blood:4; do
    PARSER="${setting%:*}" python -m search.compare "${setting#*:}" forward
done
for setting in blood:4 python:4 blood:2 python:2 blood:1 python:1; do
    PARSER="${setting%:*}" python -m search.compare "${setting#*:}" reverse
done
