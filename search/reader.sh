#!/bin/sh
set -eu
mkdir -p "${QA_DIR:?Set QA_DIR to a dedicated reader directory}"
cd "$QA_DIR"
revision=bdbb0a5e9c617c3c7ea9f3cbaf2be3ad871bcd7d
for file in tokenizer.json onnx/model_quantized.onnx; do
    curl -fLsS --retry 2 "https://huggingface.co/Xenova/distilbert-base-cased-distilled-squad/resolve/$revision/$file" -o "${file##*/}"
done
sha256sum -c - <<'HASHES'
343989712a36cd8b253efeaf8baf6a08b9d2583f78e395e83832e8ee9f8d8ee1  tokenizer.json
fb134f63a53c22ce070ccaedd3a299b57ed546e71ab391579e418e8d0bd69ee6  model_quantized.onnx
HASHES
