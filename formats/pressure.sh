#!/bin/sh
# Each child imports only the bridge it needs. Keep glibc arena reservations bounded.
set -eu
export MALLOC_ARENA_MAX=2
for first in python blood python blood python blood; do
    second=python
    if [ "$first" = python ]; then second=blood; fi
    for pair in buffer:8 stream:1 stream:2 stream:8; do
        for parser in "$first" "$second"; do
            python -m formats.pressure "$parser" "${pair%:*}" "${pair#*:}"
        done
    done
done
