"""Build independent bridge profiles and replay the native event fixtures."""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from resource import getrusage, RUSAGE_CHILDREN, RUSAGE_SELF
from shutil import copy2, copytree
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

PROFILES = ["dev", "release", "opt3", "optz"]


def probe(profile, smoke):
    start = perf_counter_ns()
    subprocess.run(["sh", "native/build.sh", profile], check=True, stdout=sys.stderr)
    build_ms = (perf_counter_ns() - start) / 1e6
    build = getrusage(RUSAGE_CHILDREN)
    from native.bench_events import fixture, trial, MultipartParser

    library = Path("native/libmultipart.so")
    samples = []
    for parts, kib in product((2, 256), (4, 64)):
        payloads, chunks = fixture(parts, kib * 1024)
        trial(MultipartParser, payloads, chunks)
        before = getrusage(RUSAGE_SELF)
        times = [trial(MultipartParser, payloads, chunks) for _ in range(2 if smoke else 15)]
        after = getrusage(RUSAGE_SELF)
        samples.append(dict(parts=parts, kib=kib, ms=times, mib_s=2000 / median(times),
                            user_ms=1000 * (after.ru_utime - before.ru_utime),
                            system_ms=1000 * (after.ru_stime - before.ru_stime),
                            minor_faults=after.ru_minflt - before.ru_minflt,
                            preemptions=after.ru_nivcsw - before.ru_nivcsw))
    print(json.dumps(dict(profile=profile, size=library.stat().st_size, build_ms=build_ms,
                          sha256=sha256(library.read_bytes()).hexdigest(),
                          build_rss_kib=build.ru_maxrss, samples=samples)))


def run(smoke):
    for rotation in range(1 if smoke else len(PROFILES)):
        for profile in PROFILES[rotation:] + PROFILES[:rotation]:
            with TemporaryDirectory() as root:
                stage = Path(root)
                copytree("pkg", stage / "pkg")
                (stage / "native").mkdir()
                for name in ("build.sh", "__init__.py", "bench_events.py", "*.blood"):
                    for path in Path("native").glob(name):
                        copy2(path, stage / "native")
                copy2(__file__, stage / "worker.py")
                args = [sys.executable, "worker.py", "--probe", profile]
                if smoke:
                    args.append("--smoke")
                subprocess.run(args, cwd=stage, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", choices=PROFILES, help=argparse.SUPPRESS)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if args.probe:
        probe(args.probe, args.smoke)
    else:
        run(args.smoke)
