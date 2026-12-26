"""Test pinned PR snapshots in isolated temporary trees without switching branches."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def heads(data):
    commits = {}
    for line in data.splitlines():
        number, commit, _ = line.split("\t")
        if int(number) in commits or not re.fullmatch("[0-9a-f]{40}", commit):
            raise ValueError(f"Invalid PR snapshot {line}")
        commits[int(number)] = commit
    return commits


def extract(commit, dest):
    archive = subprocess.check_output(["git", "archive", commit], cwd=ROOT)
    subprocess.run(["tar", "-x", "-C", dest], input=archive, check=True)


def main():
    commits = heads((ROOT / "ci/heads.tsv").read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("numbers", nargs="*", type=int)
    args = parser.parse_args()
    failures = []
    for n in args.numbers or commits:
        print(f"::group::PR #{n} {commits[n]}", flush=True)
        try:
            with TemporaryDirectory() as tmp:
                extract(commits[n], tmp)
                if n == 2:  # The independent reader needs the reference fixtures.
                    ref = Path(tmp, "reference")
                    ref.mkdir()
                    extract(commits[1], ref)
                subprocess.run(["bash", ROOT / "ci/snapshot.sh", str(n)], cwd=tmp, check=True)
        except subprocess.CalledProcessError:
            failures.append(n)
            print(f"::error::PR #{n} failed", flush=True)
        else:
            print(f"PASS #{n}", flush=True)
        finally:
            print("::endgroup::", flush=True)
    if failures:
        raise SystemExit(f"Failed PRs {failures}")


if __name__ == "__main__":
    main()
