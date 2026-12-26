"""Test pinned PR snapshots in isolated temporary trees without switching branches."""
import argparse
import os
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


def decisions():
    guide = {}
    for name in ("UPLOADS", "SEARCH"):
        text = (ROOT / f"docs/{name}.md").read_text()
        for entry in re.split(r"(?m)(?=^###? )", text):
            match = re.match(r"### \[#(\d+)\]", entry)
            if match:
                number = int(match[1])
                if number in guide:
                    raise ValueError(f"Duplicate decision for #{number}")
                guide[number] = entry.strip()
    return guide


def extract(commit, dest):
    archive = subprocess.check_output(["git", "archive", commit], cwd=ROOT)
    subprocess.run(["tar", "-x", "-C", dest], input=archive, check=True)


def main():
    commits = heads((ROOT / "ci/heads.tsv").read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("numbers", nargs="*", type=int)
    parser.add_argument("--read", action="store_true", help="show decisions without running tests")
    args = parser.parse_args()
    guide = decisions()
    numbers = args.numbers or list(commits)
    if any(n not in commits for n in numbers):
        parser.error("Choose a PR listed in ci/heads.tsv (#27 is an issue)")
    if args.read:
        print("\n\n".join(guide[n] for n in numbers))
        return
    failures = []
    for n in numbers:
        print(f"::group::PR #{n} {commits[n]}", flush=True)
        print(guide[n], flush=True)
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
            if path := os.getenv("GITHUB_STEP_SUMMARY"):
                with open(path, "a") as summary:
                    label = guide[n].splitlines()[0].removeprefix("### ")
                    outcome = "FAIL" if n in failures else "PASS"
                    print(f"- **{outcome}** {label} (`{commits[n][:7]}`)", file=summary)
    if failures:
        raise SystemExit(f"Failed PRs {failures}")


if __name__ == "__main__":
    main()
