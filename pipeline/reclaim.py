"""Drive a bounded, reclaimable page cache in each disposable reader container."""
import argparse
from itertools import product
import json
import os
from pathlib import Path
import signal
import socket
import sys
from tempfile import TemporaryFile
import time

MIB = 1 << 20
LIMIT = 320 * MIB
JOBS = ('id-cold', 'id-restarted')
WORKERS = ('shelf-0', 'shelf-1')


def counters(group):
    events = dict(line.split() for line in (group / 'memory.events').read_text().splitlines())
    stat = dict(line.split() for line in (group / 'memory.stat').read_text().splitlines())
    result = dict(events_max=int(events['max']), pgscan=int(stat['pgscan']),
                  pgsteal=int(stat['pgsteal']), oom=int(events['oom']),
                  oom_kill=int(events['oom_kill']))
    psi = group / 'memory.pressure'
    if psi.exists():
        for line in psi.read_text().splitlines():
            kind, *values = line.split()
            result[kind + '_us'] = int(dict(v.split('=') for v in values)['total'])
    return result


def probe(folder, group, job, worker, *, blocks=248, sleep=time.sleep):
    ready, stop = folder / 'ready', folder / 'stop'
    limit = int((group / 'memory.max').read_text())
    if limit != LIMIT or not 1 <= blocks <= 248 or stop.exists() or ready.exists():
        raise ValueError('Expected a fresh reader with a 320 MiB limit')
    buffer = bytearray(os.urandom(MIB))
    # The open file has no directory entry, even if kubectl disconnects.
    with TemporaryFile(dir=folder) as cache:
        # Dirty pages compete with the reader before Linux can reclaim them.
        # Finish each small batch before charging the next to this cgroup.
        for written in range(1, blocks + 1):
            cache.write(buffer)
            if written % 8 == 0 or written == blocks:
                cache.flush()
                os.fsync(cache.fileno())
        before = counters(group)
        started = time.time_ns()
        reads = 0
        ready.touch(exist_ok=False)
        try:
            while not stop.exists():
                cache.seek(0)
                for _ in range(blocks):
                    if cache.readinto(buffer) != MIB:
                        raise IOError('Incomplete file-cache pass')
                reads += 1
                sleep(1)
            stopped = time.time_ns()
            after = counters(group)
            peak = group / 'memory.peak'
            return dict(job=job, worker=worker, started_ns=started, stopped_ns=stopped,
                        reads=reads, max_bytes=limit,
                        current_bytes=int((group / 'memory.current').read_text()),
                        peak_bytes=int(peak.read_text()) if peak.exists() else None,
                        # Include OOM events from startup and prefill as well.
                        oom=after['oom'], oom_kill=after['oom_kill'],
                        **{k: after[k] - before[k] if k in before else None
                           for k in ('events_max', 'pgscan', 'pgsteal', 'some_us', 'full_us')})
        finally:
            ready.unlink()


def report(rows):
    pending = set(product(JOBS, WORKERS))
    values = []
    for row in rows:
        key = row['job'], row['worker']
        if key not in pending:
            raise ValueError(f'Unexpected reader {key}')
        pending.remove(key)
        required = ('started_ns', 'stopped_ns', 'reads', 'current_bytes',
                    'events_max', 'pgscan', 'pgsteal')
        if (row['max_bytes'] != LIMIT or
                any(type(row[k]) is not int or row[k] for k in ('oom', 'oom_kill')) or
                any(type(row[k]) is not int or row[k] <= 0 for k in required) or
                row['started_ns'] >= row['stopped_ns']):
            raise ValueError(f'Expected measured reclaim without OOM in {key}')
        for k in ('peak_bytes', 'some_us', 'full_us'):
            if row[k] is not None and (type(row[k]) is not int or row[k] < 0):
                raise ValueError(f'Invalid {k} for {key}')
        if row['peak_bytes'] is not None and row['peak_bytes'] < row['current_bytes']:
            raise ValueError(f'Peak memory below current usage for {key}')
        values.append(row)
    if pending:
        raise ValueError(f'Missing readers {pending}')
    for job in JOBS:
        pair = [r for r in values if r['job'] == job]
        if max(r['started_ns'] for r in pair) >= min(r['stopped_ns'] for r in pair):
            raise ValueError(f'Reader pressure intervals did not overlap in {job}')
    fields = 'job worker reads events_max pgscan pgsteal some_us full_us peak_bytes'
    print(fields)
    for row in values:
        print(*(row[k] for k in fields.split()))
    print('Total pages reclaimed', sum(row['pgsteal'] for row in values))


def check_windows(probes, requests):
    intervals = {(r["job"], r["worker"]): r for r in probes}
    pending = set(intervals)
    for row in requests:
        target = "shelf-" + str(row["producer"])
        key = "id-" + row["phase"], target
        window = intervals.get(key)
        end = row["started_ns"] + round(row["total_ms"] * 1e6)
        if (row["worker"] != target or not window or row["started_ns"] < window["started_ns"]
                or end > window["stopped_ns"]):
            raise ValueError("Request outside matching reader pressure interval")
        pending.discard(key)
    if pending or not intervals:
        raise ValueError("Expected requests for every reader pressure interval")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--report', action='store_true')
    mode.add_argument('--job', choices=(*JOBS, 'local'))
    cli.add_argument("--requests", type=Path)
    args = cli.parse_args()
    if args.report:
        rows = list(map(json.loads, sys.stdin))
        report(rows)
        if args.requests:
            with args.requests.open() as requests:
                check_windows(rows, map(json.loads, requests))
        return
    worker = socket.gethostname()
    mounts = [line.split() for line in Path('/proc/self/mountinfo').read_text().splitlines()]
    if worker not in WORKERS or not any(
            m[4] == '/pressure' and m[m.index('-') + 1] in ('ext4', 'xfs', 'overlay', 'btrfs')
            for m in mounts):
        cli.error('Requires a shelf pod and a disk-backed /pressure mount')
    signal.alarm(480)
    print(json.dumps(probe(Path('/pressure'), Path('/sys/fs/cgroup'), args.job, worker)))


if __name__ == '__main__':
    main()
