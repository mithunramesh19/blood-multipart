#!/usr/bin/env bash
# SQuAD 2.0 dev, official SQuAD Explorer, CC BY-SA 4.0.
set -euo pipefail
path=${QA_DIR:?Set QA_DIR}/dev-v2.0.json
verify() {
    printf '%s  %s\n' 80a5225e94905956a6446d296ca1093975c4d3b3260f1d6c8f68bc2ab77182d8 "$1" | sha256sum -c -
}
if [[ -f $path ]]; then
    verify "$path"
else
    mkdir -p "$QA_DIR"
    tmp=$(mktemp "$path.XXXXXX")
    trap 'rm -f "$tmp"' EXIT
    curl --fail --silent --show-error --location --retry 2 \
        https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v2.0.json -o "$tmp"
    verify "$tmp"
    mv "$tmp" "$path"
fi
