"""Replay identical #51 ASGI reads against both parsers on Linux."""
from hashlib import sha256
import json
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from time import perf_counter_ns

from native.borrow import verify
from service.upload import DATA, PARSERS, fixture


def cut(body, lengths):
    if sum(lengths) != len(body) or any(n <= 0 for n in lengths):
        raise ValueError("Trace does not cover the complete request")
    start, chunks = 0, []
    for n in lengths:
        chunks.append(body[start:start+n])
        start += n
    return chunks


def replay(smoke=False):
    rounds = 1 if smoke else 5
    traces = Path(__file__).with_name('loopback.jsonl').read_text().splitlines()
    for line in traces:
        source = json.loads(line)
        trial = source['trial']
        if smoke and trial:
            continue
        files, kib = source['files'], source['sender_kib']
        sent, expected = fixture(DATA, files, kib * 1024)
        target = ([len(x) for x in expected.values()], sha256(DATA).digest())
        observed = cut(b''.join(sent), source['reads'])
        schedules = [('asgi', observed), ('sender', sent)]
        for schedule, chunks in schedules[::(-1 if trial % 2 else 1)]:
            row = dict(files=files, sender_kib=kib, trial=trial, origin=source['parser'],
                       schedule=schedule, writes=len(chunks), rounds=rounds,
                       cpu_ms={}, wall_ms={}, faults={}, preemptions={})
            # Alternate independently of which parser produced the trace.
            for name in reversed(PARSERS) if trial // 2 % 2 else PARSERS:
                verify(PARSERS[name], chunks, 'view', target)
                before = getrusage(RUSAGE_SELF)
                start = perf_counter_ns()
                for _ in range(rounds):
                    verify(PARSERS[name], chunks, 'view', target)
                elapsed = perf_counter_ns() - start
                after = getrusage(RUSAGE_SELF)
                cpu = after.ru_utime - before.ru_utime + after.ru_stime - before.ru_stime
                row['cpu_ms'][name] = 1000 * cpu / rounds
                row['wall_ms'][name] = elapsed / 1e6 / rounds
                row['faults'][name] = after.ru_minflt - before.ru_minflt
                row['preemptions'][name] = after.ru_nivcsw - before.ru_nivcsw
            yield row


if __name__ == '__main__':
    for row in replay():
        print(json.dumps(row))
