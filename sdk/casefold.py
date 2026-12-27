"""Run from root of checkout with sdk.profile_wiki and sdk.profile_memory using installed wheel only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import blood_ingest


with TemporaryDirectory() as root:
    root = Path(root)
    for name in ("base", "candidate"):
        target = root / name / "blood_ingest"
        shutil.copytree(Path(blood_ingest.__file__).parent, target, ignore=shutil.ignore_patterns("__pycache__"))
    path = root / "candidate" / "blood_ingest" / "postings" / "encoder.py"
    text = path.read_text()
    old = r's.replace("\0", " ") for s in passages).casefold()'
    new = r's.replace("\0", " ").casefold() for s in passages)'
    if text.count(old) != 1:
        raise ValueError("Encoder source changed")
    path.write_text(text.replace(old, new))

    for trial in range(8):
        for variant in (("candidate", "base") if trial%2 else ("base", "candidate")):
            output = subprocess.check_output(
                [sys.executable, "-m", "sdk.profile_wiki", "blood", "blood"],
                env=dict(os.environ, PYTHONPATH=str(root / variant)))
            print(json.dumps(dict(variant=variant, trial=trial, **json.loads(output))), flush=True)
    subprocess.run([sys.executable, "-m", "sdk.profile_memory"],
                   env=dict(os.environ, PYTHONPATH=str(root / "candidate")), stdout=sys.stderr, check=True)
