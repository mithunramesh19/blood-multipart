#!/usr/bin/env bash
# Called by lab/kind.sh only in the disposable cluster created for this run.
set -euo pipefail
: "${KUBECONFIG:?Run bash lab/kind.sh answers}"
name=$1
out=$2
test "$(kubectl config current-context)" = "kind-$name"
kind load docker-image blood-answer:local --name "$name"
kubectl apply -f pipeline/cluster.yaml
if ! kubectl wait --for=condition=complete job/gradio --timeout=380s; then
    kubectl get pods -o wide
    kubectl describe job/gradio
    kubectl logs job/gradio --tail=30 || true
    kubectl logs deployment/reader --tail=10 || true
    exit 1
fi
# Kubernetes merges stderr summaries into the structured stdout stream.
kubectl logs job/gradio | grep '^{' > "$out/answers.jsonl"
kubectl get pods -o wide
python -m pipeline.gateway --report < "$out/answers.jsonl"
python -m pipeline.parity < "$out/answers.jsonl"
echo "Validated worker results in $out/answers.jsonl"
if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
    echo "data=$out/answers.jsonl" >> "$GITHUB_OUTPUT"
fi
bash pipeline/stress.sh "$out"
bash pipeline/id_cluster.sh "$out"
