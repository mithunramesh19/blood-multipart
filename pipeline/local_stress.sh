#!/usr/bin/env bash
# Local control for the Kubernetes run. Use an installed wheel and a free port pair.
set -euo pipefail
out=$(mktemp -d)
echo "Results in $out" >&2
base=${PORT:-18150}
policy=${1:-burst}
case "$policy" in
    burst|queued) ;;
    *) echo 'Usage: bash pipeline/local_stress.sh [burst|queued]' >&2; exit 2 ;;
esac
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
    for i in 0 1; do
        JOB_COMPLETION_INDEX=$i python -m pipeline.stress --policy "$policy" --phase "$phase" \
            --worker "http://127.0.0.1:$((base+i))" > "$out/$phase-$i.jsonl" &
        pids+=("$!")
    done
    wait "${pids[2]}"
    wait "${pids[3]}"
    stop
done
cat "$out"/{cold,restarted}-{0,1}.jsonl > "$out/stress.jsonl"
python -m pipeline.stress --report < "$out/stress.jsonl"
