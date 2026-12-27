#!/usr/bin/env bash
# Run inside lab/kind.sh after pipeline/cluster.sh has loaded blood-answer:local.
set -euo pipefail
out=$1
test "${KUBECONFIG:?Run bash lab/kind.sh answers}" = "$out/config"
name="blood-${out##*.}"
test "$(kubectl config current-context)" = "kind-${name,,}"

diagnose() {
    kubectl get pods,pvc -o wide || true
    kubectl describe pods -l app=shelf || true
    kubectl logs -l app=shelf --tail=20 --prefix || true
    kubectl logs -l job-name="stress-$phase" --tail=30 --prefix || true
}
phase=cold
trap diagnose ERR
kubectl apply -f pipeline/stress.yaml -l lab-role=storage
: > "$out/stress.jsonl"
for phase in cold restarted; do
    if [[ $phase == restarted ]]; then
        kubectl rollout restart statefulset/shelf
    fi
    kubectl rollout status statefulset/shelf --timeout=150s
    for i in 0 1; do
        uid=$(kubectl get pod "shelf-$i" -o jsonpath='{.metadata.uid}')
        test -n "$uid"
        if [[ $phase == cold ]]; then
            original[i]=$uid
        else
            test "$uid" != "${original[i]}"
        fi
        echo "$phase shelf-$i $uid"
    done
    sed -e "s/stress-cold/stress-$phase/" -e "s/\"cold\"/\"$phase\"/" pipeline/stress.yaml |
        kubectl apply -f - -l lab-role=producer
    kubectl wait --for=condition=complete "job/stress-$phase" --timeout=380s
    for i in 0 1; do
        kubectl logs -l "job-name=stress-$phase,batch.kubernetes.io/job-completion-index=$i" \
            --tail=-1 | grep '^{' >> "$out/stress.jsonl"
    done
done
kubectl get pods,pvc -o wide
python -m pipeline.stress --report < "$out/stress.jsonl"
if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
    echo "stress=$out/stress.jsonl" >> "$GITHUB_OUTPUT"
fi
