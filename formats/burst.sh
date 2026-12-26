#!/bin/sh
set -eu
for order in '1 4' '4 1'; do
    for pair in 262144:8 1048576:2 2097152:1 2097152:8; do
        for parser in python blood; do
            for threshold in $order; do
                PARSER=$parser python -m formats.burst "$threshold" --size "${pair%:*}" --clients "${pair#*:}"
            done
        done
    done
done
