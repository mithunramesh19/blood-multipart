#!/usr/bin/env bash
# Build only from this checkout. Never recursively package a benchmark directory.
set -euo pipefail
[[ $(uname -sm) == 'Linux x86_64' ]] || { echo 'Requires Linux x86-64' >&2; exit 1; }
out=$(realpath -m "${1:-dist}")
cd "$(dirname "$0")/.."
sh native/build.sh
sh search/build_split.sh
sh postings/build.sh
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp sdk/{setup.py,pyproject.toml,PACKAGE.md} "$stage"
pkg="$stage/blood_ingest"
mkdir -p "$pkg"/{native,search,postings,examples}
cp sdk/src/blood_ingest/{__init__,store,client}.py sdk/CHANGELOG.md "$pkg/"
cp sdk/examples/{offline,remote}.py "$pkg/examples/"
cp native/{__init__.py,libmultipart.so} "$pkg/native/"
cp search/{blood_split.py,libsplit.so,chunks.py,fts.py,heldout.py} "$pkg/search/"
cp postings/{index.py,release.so,encoder.py,bm25.py} "$pkg/postings/"
python -m pip wheel --no-deps --wheel-dir "$out" "$stage"
