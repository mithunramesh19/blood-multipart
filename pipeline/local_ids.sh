#!/usr/bin/env bash
# Local two-worker control. Use free loopback ports and a new directory per run.
set -euo pipefail
out=$(mktemp -d)
echo "Results in $out" >&2
base=${PORT:-18240}
pids=()
stop() {
    for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
    for pid in "${pids[@]}"; do wait "$pid" || true; done
    pids=()
}
trap stop EXIT
for phase in cold restarted; do
    for i in 0 1; do
        python -m pipeline.shelf --port "$((base+i))" --folder "$out/data" 2>>"$out/reader-$i.log" &
        pids+=("$!")
    done
    if [[ $phase == cold ]]; then
        JOB_COMPLETION_INDEX=0 python -m pipeline.by_id --phase publish \
            --worker "http://127.0.0.1:$base" > "$out/publish.jsonl"
        read -r PYTHON_ID BLOOD_ID < <(python -c '
import json, sys
ids = {r["engine"]: r["snapshot_id"] for r in map(json.loads, sys.stdin)}
print(ids["python"], ids["blood"])' < "$out/publish.jsonl")
        export PYTHON_ID BLOOD_ID
    fi
    for i in 0 1; do
        JOB_COMPLETION_INDEX=$i python -m pipeline.by_id --phase "$phase" \
            --worker "http://127.0.0.1:$((base+i))" > "$out/$phase-$i.jsonl" &
        pids+=("$!")
    done
    wait "${pids[2]}"
    wait "${pids[3]}"
    stop
done
cat "$out/publish.jsonl" "$out"/{cold,restarted}-{0,1}.jsonl > "$out/by-id.jsonl"
python -m pipeline.id_report < "$out/by-id.jsonl"
