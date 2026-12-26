#!/bin/sh
set -eu
for order in '1 4' '4 1'; do
    for size in 262144 2097152; do
        for parser in python blood; do
            for threshold in $order; do
                PARSER=$parser python -m formats.burst "$threshold" --size "$size"
            done
        done
    done
done
