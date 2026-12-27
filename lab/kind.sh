#!/usr/bin/env bash
# Run from repository root. Never target the user's current cluster.
set -euo pipefail
out=$(mktemp -d)
name="blood-${out##*.}"
name=${name,,}
export KIND_EXPERIMENTAL_PROVIDER=docker
export KUBECONFIG="$out/config"
echo "Run directory $out"
for tool in docker kind kubectl; do command -v "$tool"; done
if [[ ${1:-} == answers ]]; then bash pipeline/image.sh; fi
bash lab/image.sh
node=kindest/node:v1.32.2@sha256:142f543559cc55d64e1ab9341df08e5ced84bd2e893736da8f51320f26f5950b
kind create cluster --name "$name" --image "$node" --wait 120s
trap 'kind delete cluster --name "$name"' EXIT
kind load docker-image blood-lab:local --name "$name"
kubectl apply -f lab/job.yaml
if ! kubectl wait --for=condition=complete job/multipart --timeout=210s; then
    kubectl describe pods -l job-name=multipart
    kubectl logs -l job-name=multipart --tail=20 || true
    exit 1
fi
kubectl get pods -l job-name=multipart -o name > "$out/pods"
test "$(wc -l < "$out/pods")" -eq 2
while read -r pod; do
    log="$out/${pod#pod/}.jsonl"
    kubectl logs "$pod" > "$log"
    test "$(wc -l < "$log")" -eq 512
    echo "Verified input for $pod"
    python -m native.streams --report < "$log"
done < "$out/pods"
if [[ ${1:-} == answers ]]; then bash pipeline/cluster.sh "$name" "$out"; fi
