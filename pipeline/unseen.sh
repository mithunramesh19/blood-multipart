#!/usr/bin/env bash
set -euo pipefail
file=${QA_DIR:?}/new-wiki.json
mkdir -p "$QA_DIR"
rev=077771091a3993f5310cabc98f24a41d067c36cf
blob=8a0b5b0a4a7cb4410835118f9f76f35be2545c2c
verify() {
    echo "1d50a0ca4cdab88d038b52ea8a2d0510af6038d7f41a0a256b9659237769d0ee  $1" | sha256sum -c -
}
if test -f "$file"; then
    verify "$file"
else
    tmp=$(mktemp "$file.XXXXXX")
    trap 'rm -f "$tmp"' EXIT
    if ! curl -fsSL --retry 2 "https://raw.githubusercontent.com/modestyachts/squadshifts-website/$rev/datasets/new_wiki_v1.0.json" -o "$tmp"; then
        curl -fsSL --retry 3 -H 'Accept: application/vnd.github.raw+json' \
          "https://api.github.com/repos/modestyachts/squadshifts-website/git/blobs/$blob" -o "$tmp"
    fi
    verify "$tmp"
    mv "$tmp" "$file"
fi
