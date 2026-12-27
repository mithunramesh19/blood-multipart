#!/usr/bin/env bash
set -euo pipefail
file=${QA_DIR:?}/new-wiki.json
rev=077771091a3993f5310cabc98f24a41d067c36cf
if ! test -f "$file"; then
    curl -fsSL --retry 3 "https://raw.githubusercontent.com/modestyachts/squadshifts-website/$rev/datasets/new_wiki_v1.0.json" -o "$file.tmp"
    mv "$file.tmp" "$file"
fi
echo "1d50a0ca4cdab88d038b52ea8a2d0510af6038d7f41a0a256b9659237769d0ee  $file" | sha256sum -c -
