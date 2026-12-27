#!/usr/bin/env bash
# Run after building the native bridge and passage splitter with the pinned toolchain.
set -euo pipefail
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/app/qa"
python -m pip install --target "$stage/deps" --no-compile -r service/requirements.txt -r search/reader-requirements.txt
cp "$QA_DIR"/{dev.json,tokenizer.json,model_quantized.onnx} "$stage/app/qa/"
cp --parents native/{__init__.py,libmultipart.so} search/{*.py,libsplit.so} service/upload.py formats/pressure.py pipeline/{gateway,worker}.py "$stage/app/"
docker build --network none -f pipeline/Dockerfile -t blood-answer:local "$stage"
