#!/bin/sh
set -eu
mkdir -p "${POTION_DIR:?Set POTION_DIR to a dedicated model directory}"
cd "$POTION_DIR"
revision=bf8b056651a2c21b8d2565580b8569da283cab23
for file in config.json tokenizer.json model.safetensors; do
    curl -fLsS --retry 2 "https://huggingface.co/minishlab/potion-base-8M/resolve/$revision/$file" -o "$file"
done
sha256sum -c - <<'HASHES'
2a6ac0e9aaa356a68a5688070db78fc3a464fefe85d2f06a1905ce3718687553  config.json
e67e803f624fb4d67dea1c730d06e1067e1b14d830e2c2202569e3ef0f70bb50  tokenizer.json
f65d0f325faadc1e121c319e2faa41170d3fa07d8c89abd48ca5358d9a223de2  model.safetensors
HASHES
