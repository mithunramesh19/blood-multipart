#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
for mode in baseline state counter; do
    root="$stage/$mode"
    mkdir -p "$root/native"
    cp -R pkg "$root/"
    cp native/*.blood native/build.sh native/__init__.py "$root/native/"
    if [ "$mode" != baseline ]; then
        python native/boundary/stage.py "$root" "$mode"
    fi
    sh "$root/native/build.sh" >&2
done
cp native/test_boundaries.py "$stage/baseline/native/"
cp -R native/boundary "$stage/baseline/native/"
cd "$stage/baseline"
case "${1:-}" in
    "") python -m native.boundary.bench "$stage" ;;
    --prefix) python -m native.boundary.prefix "$stage" ;;
    *) exit 2 ;;
esac
