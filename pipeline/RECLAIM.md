# Did the reader actually reclaim memory?

![Measure page reclaim before and after replacing the two readers](reclaim.png)

[PR #66](https://github.com/mithunramesh19/blood-multipart/pull/66) showed
the service fitting inside 384 MiB. The [eight reader samples](https://github.com/mithunramesh19/blood-multipart/actions/runs/52043403114/job/160917210434)
peaked at 188,514,304–211,877,888 bytes. All eight recorded zero hits on
the memory limit. A smaller budget alone could still leave the readers idle
below the cap.

The [probe](reclaim.py) borrows a technique from the
[Linux memory controller selftests](https://github.com/torvalds/linux/blob/a79543c10b2022bbe6bc557a4c2f945f3b959e9e/tools/testing/selftests/cgroup/test_memcontrol.c#L848-L890).
Read a file bigger than the cache that fits alongside the running model.
Under pressure, Linux can discard clean file pages, then read them back.

```text
one shelf container  ·  320 MiB shared cap
┌─────────────────────────────────────────────────────┐
│ reader + model        probe + 1 MiB reusable buffer  │
│            ↕             ↕                          │
│          page cache  ←  repeated reads              │
└───────────────────────────────┬─────────────────────┘
                                │
                       248 MiB disk file
                 private to this reader pod
```

Each fresh shelf runs one probe through kubectl exec inside the reader
container. A separate sidecar would have a different memory budget.
The probe writes a private file to a disk-backed emptyDir. It flushes
and syncs every 8 MiB, including the last partial batch. A single flush
after 248 MiB can let dirty pages compete with the model before Linux
can reclaim them. An [earlier run](https://github.com/mithunramesh19/blood-multipart/actions/runs/52052189737)
lost a reader to OOM during setup. The logs establish the kill, but
do not establish how many pages were dirty. This change keeps both
the workload and memory limit fixed. A writeback error aborts setup.

After the final sync the probe takes baseline counters and creates `/pressure/ready`. It rereads the
file, pausing one second between passes, until the harness creates
`/pressure/stop`. An alarm limits the process to eight minutes. Closing
the temporary file releases its storage. No host cache flush, privileged
container or cgroup writes are involved.

## Verify the evidence

```sh
python -m unittest pipeline.test_reclaim
python -m pipeline.reclaim --report < reclaim.jsonl
```

The tests use 1 MiB and 9 MiB files with simulated counters. Only the second command
evaluates a captured cluster run. It requires four distinct records, one
for each reader in each of the cold and restarted phases.

| Field | Meaning | Acceptance |
| --- | --- | --- |
| max_bytes | memory.max for this reader | 335,544,320 bytes |
| events_max | charges that reached the limit after prefill | positive |
| pgscan, pgsteal | pages scanned and reclaimed after prefill | both positive |
| oom, oom_kill | cumulative cgroup events including startup | both zero |
| some_us, full_us | memory stall microseconds during the interval | null if PSI unavailable |
| current_bytes, peak_bytes | cgroup use at stop and lifetime high water | peak can be unavailable |

[Kernel counter definitions](https://github.com/torvalds/linux/blob/a79543c10b2022bbe6bc557a4c2f945f3b959e9e/Documentation/admin-guide/cgroup-v2.rst#L1471)
and [pressure stall accounting](https://docs.kernel.org/accounting/psi.html)
explain the units. The interval starts before producer startup and ends
after the requests finish. Counters cover the whole container, including
the probe and both language paths. Read traffic also competes for CPU
and storage. These records demonstrate reclaim during a workload phase.
Use paired request timings and exact citations to compare the language
paths. An otherwise identical run without the probe would be needed to
isolate the effect of this added load.

## Reproduce the two-reader protocol

Run `bash lab/check.sh answers` with [the pinned tools](CLUSTER.md). The
[cluster harness](id_cluster.sh) starts a fresh pair of readers for this
test. A separate Job publishes one immutable ID per splitter and hands
only those IDs to the query Jobs via a private ConfigMap. Each producer
runs both modes on its assigned questions, then repeats in reverse order
after both reader UIDs change. The mounted volume preserves both indexes.
Original text is still needed by the benchmark to score and run controls.

Replay both files from the by-id Actions artifact after setting up the
[reference corpus](UNSEEN.md).

```sh
python -m pipeline.id_report < by-id.jsonl
python -m pipeline.reclaim --report --requests by-id.jsonl < reclaim.jsonl
```

Every single-node request interval must fit inside its own replica's
pressure interval. This is a combined CPU, I/O and memory workload.
Counts are per worker and phase, shared by both implementations. They
cannot establish which engine caused reclaim.
