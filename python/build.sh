#!/bin/sh
# Compile the Blood library into the package. With --wheel, also build dist/*.whl.
set -eu
cd "$(dirname "$0")/.."
lib=python/blood_multipart/libmultipart.so
blood build bridge --release --emit cdylib -o "$lib.new"
# Replace the file instead of rewriting one that a running worker has loaded.
mv "$lib.new" "$lib"
if [ "${1:-}" = --wheel ]; then
    python3 -m pip wheel --quiet --no-deps --wheel-dir dist ./python
    ls dist
fi
