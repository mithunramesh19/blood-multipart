#!/bin/sh
# Run from the repository root after sh native/build.sh.
set -eu
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
python -m venv "$stage/env"
"$stage/env/bin/python" -m pip install -q -r service/requirements.txt
"$stage/env/bin/python" -m pip check
"$stage/env/bin/python" -m unittest service.test_upload service.test_coalesce service.test_disconnect service.test_replay
"$stage/env/bin/python" -m service.report < service/uploads.jsonl
"$stage/env/bin/python" -m service.coalesce_report < service/coalesce.jsonl
"$stage/env/bin/python" -m service.loopback --smoke
