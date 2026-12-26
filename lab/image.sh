#!/usr/bin/env bash
set -euo pipefail
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/native"
cp native/{__init__.py,libmultipart.so,streams.py} "$stage/native/"
python - "$stage" <<'PY'
import python_multipart as package
from pathlib import Path
import shutil
import sys
if package.__version__ != '0.0.37':
    raise RuntimeError('Install parity/requirements.txt first')
shutil.copytree(Path(package.__file__).parent, Path(sys.argv[1]) / 'python_multipart',
                ignore=shutil.ignore_patterns('__pycache__'))
PY
docker build --network none -t blood-lab:local -f "$(dirname "$0")/Dockerfile" "$stage"
