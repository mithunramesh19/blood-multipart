#!/usr/bin/env bash
# Only for the disposable cluster made by lab/kind.sh.
set -euo pipefail
out=$1
test "${KUBECONFIG:?Run bash lab/kind.sh answers}" = "$out/config"
name="blood-${out##*.}"
test "$(kubectl config current-context)" = "kind-${name,,}"

diagnose() {
    kubectl get pods,pvc -o wide || true
    kubectl describe pods -l app=shelf || true
    kubectl logs -l app=shelf --tail=20 --prefix || true
    kubectl logs -l app=shelf --previous --tail=20 --prefix || true
    kubectl logs -l "job-name=$job" --tail=30 --prefix || true
    kubectl get events --sort-by=.lastTimestamp | tail -25 || true
}
job=none
trap diagnose ERR
: > "$out/memory.jsonl"
for policy in burst queued; do
    # Separate snapshot folders force one cold build per engine in both runs.
    manifest="$out/$policy.yaml"
    sed -e "s|/data/burst|/data/$policy|" -e "s/\"burst\"/\"$policy\"/" \
        pipeline/stress.yaml > "$manifest"
    kubectl apply -f "$manifest" -l lab-role=storage
    results="$out/$policy.jsonl"
    : > "$results"
    for phase in cold restarted; do
        job="stress-$policy-$phase"
        if [[ $phase == restarted ]]; then
            kubectl rollout restart statefulset/shelf
        fi
        kubectl rollout status statefulset/shelf --timeout=150s
        for i in 0 1; do
            uid=$(kubectl get pod "shelf-$i" -o jsonpath='{.metadata.uid}')
            test -n "$uid"
            test "$uid" != "${previous[i]:-}"
            previous[i]=$uid
            echo "$job shelf-$i $uid"
        done
        sed -e "s/stress-cold/$job/" -e "s/\"cold\"/\"$phase\"/" "$manifest" |
            kubectl apply -f - -l lab-role=producer
        kubectl wait --for=condition=complete "job/$job" --timeout=380s
        for i in 0 1; do
            test "$(kubectl get pod "shelf-$i" -o jsonpath='{.metadata.uid}')" = "${previous[i]}"
            test "$(kubectl get pod "shelf-$i" -o jsonpath='{.status.containerStatuses[0].restartCount}')" = 0
            kubectl exec "shelf-$i" -- python -c '
from pathlib import Path
import json, socket, sys
stats = {"job": sys.argv[1], "worker": socket.gethostname()}
for name in ("memory.max", "memory.current", "memory.peak", "memory.events"):
    path = Path("/sys/fs/cgroup") / name
    if path.exists():
        stats[name] = path.read_text().strip()
print(json.dumps(stats))' "$job" | tee -a "$out/memory.jsonl"
            kubectl logs -l "job-name=$job,batch.kubernetes.io/job-completion-index=$i" \
                --tail=-1 | grep '^{' >> "$results"
        done
    done
    kubectl get pods,pvc -o wide
    python -m pipeline.stress --report < "$results"
done
if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
    echo "stress=$out/burst.jsonl" >> "$GITHUB_OUTPUT"
    echo "queued=$out/queued.jsonl" >> "$GITHUB_OUTPUT"
    echo "memory=$out/memory.jsonl" >> "$GITHUB_OUTPUT"
fi
