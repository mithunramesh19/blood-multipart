#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
bash "$root/sdk/build.sh" "$work"
cd "$work"
python -m pip download --only-binary=:all: --no-deps --require-hashes -r "$root/parity/requirements.txt"
python -m venv clean
unset PYTHONPATH
clean/bin/python -m pip install --no-index --find-links . blood_ingest-*.whl
clean/bin/python -m pip check
cp "$root/sdk/"{test_sdk,test_client,demo}.py .
clean/bin/python -m unittest test_sdk test_client
clean/bin/python demo.py
clean/bin/python -m blood_ingest.examples.offline
clean/bin/python -m blood_ingest.examples.remote --help
if [[ ${1:-} == --new-wiki ]]; then
    cd "$root"
    "$work/clean/bin/python" -m sdk.new_wiki > "$work/parity.jsonl"
    "$work/clean/bin/python" -m sdk.profile_wiki blood blood
    "$work/clean/bin/python" -m sdk.store_bench --smoke > "$work/store.jsonl"
    "$work/clean/bin/python" -c 'from sdk.reuse_wiki import measure, additional; list(measure(*additional(), rounds=1))'
fi
