#!/usr/bin/env bash
# Follow pipeline/stress.sh in the same disposable single-node kind cluster.
set -Eeuo pipefail
out=$1
test "${KUBECONFIG:?Run bash lab/kind.sh answers}" = "$out/config"
name="blood-${out##*.}"
test "$(kubectl config current-context)" = "kind-${name,,}"

job=none
diagnose() {
    trap - ERR
    kubectl get pods,jobs,pvc -o wide || true
    kubectl describe pods -l app=shelf || true
    kubectl logs -l app=shelf --tail=20 --prefix || true
    kubectl logs -l "job-name=$job" --tail=30 --prefix || true
    kubectl get events --sort-by=.lastTimestamp | tail -25 || true
}
trap diagnose ERR
results="$out/by-id.jsonl"
pressure="$out/reclaim.jsonl"
: > "$results"
: > "$pressure"

run_job() {
    job="id-$1"
    local count=$2 deadline state i config=""
    if [[ $1 == publish ]]; then config="/envFrom:/d"; fi
    # Publish once. Only the two indexed query Jobs consume the resulting IDs.
    sed -e "s/id-cold/$job/" -e "s/\"cold\"/\"$1\"/" \
        -e "s/completions: 2/completions: $count/" -e "s/parallelism: 2/parallelism: $count/" \
        -e "$config" \
        pipeline/id_job.yaml | kubectl create -f -
    deadline=$((SECONDS + 380))
    while true; do
        state=$(kubectl get "job/$job" -o jsonpath='{range .status.conditions[?(@.status=="True")]}{.type}{" "}{end}')
        case "$state" in
            *Failed*|*FailureTarget*) echo "$job failed" >&2; return 1 ;;
            *Complete*) break ;;
        esac
        if ((SECONDS >= deadline)); then echo "$job timed out" >&2; return 1; fi
        sleep 2
    done
    for ((i=0; i<count; i++)); do
        kubectl logs -l "job-name=$job,batch.kubernetes.io/job-completion-index=$i" \
            --tail=-1 | grep '^{' >> "$results"
    done
}

for i in 0 1; do
    previous[i]=$(kubectl get pod "shelf-$i" -o jsonpath='{.metadata.uid}')
    test -n "${previous[i]}"
done
# Default emptyDir medium uses node storage. Never use tmpfs for this probe.
sed -e 's|/data/burst|/data/ids|' -e 's/memory: 384Mi/memory: 320Mi/' \
    -e '/mountPath: \/data,/a\            - {mountPath: /pressure, name: pressure}' \
    -e '/claimName: shelf-data/a\        - name: pressure\n          emptyDir: {sizeLimit: 320Mi}' \
    pipeline/stress.yaml > "$out/id-storage.yaml"
kubectl apply -f "$out/id-storage.yaml" -l lab-role=storage
for phase in cold restarted; do
    if [[ $phase == restarted ]]; then
        kubectl rollout restart statefulset/shelf
    fi
    kubectl rollout status statefulset/shelf --timeout=150s
    for i in 0 1; do
        uid=$(kubectl get pod "shelf-$i" -o jsonpath='{.metadata.uid}')
        test -n "$uid"
        test "$uid" != "${previous[i]}"
        previous[i]=$uid
        echo "id-$phase shelf-$i $uid"
        kubectl exec "shelf-$i" -- python -m pipeline.reclaim --job "id-$phase" \
            > "$out/$phase-$i.probe" &
        probes[i]=$!
    done
    deadline=$((SECONDS + 60))
    for i in 0 1; do
        until kubectl exec "shelf-$i" -- test -f /pressure/ready; do
            kill -0 "${probes[i]}"
            test "$SECONDS" -lt "$deadline"
            sleep 1
        done
    done
    if [[ $phase == cold ]]; then
        run_job publish 1
        python - "$results" > "$out/ids.env" <<'PY'
import json, re, sys
with open(sys.argv[1]) as stream:
    rows = list(map(json.loads, stream))
if len(rows) != 2 or {r["engine"] for r in rows} != {"python", "blood"}:
    raise ValueError("Expected one publication per engine")
for row in rows:
    if not re.fullmatch("[0-9a-f]{64}", row["snapshot_id"]):
        raise ValueError("Malformed snapshot ID")
    print(row["engine"].upper() + "_ID=" + row["snapshot_id"])
PY
        kubectl create configmap snapshot-ids --from-env-file="$out/ids.env"
    fi
    run_job "$phase" 2
    for i in 0 1; do
        kubectl exec "shelf-$i" -- touch /pressure/stop
    done
    for i in 0 1; do
        wait "${probes[i]}"
        cat "$out/$phase-$i.probe" >> "$pressure"
        test "$(kubectl get pod "shelf-$i" -o jsonpath='{.metadata.uid}')" = "${previous[i]}"
        test "$(kubectl get pod "shelf-$i" -o jsonpath='{.status.containerStatuses[0].restartCount}')" = 0
    done
done
test "$(wc -l < "$results")" -eq 386
test "$(wc -l < "$pressure")" -eq 4
python -m pipeline.id_report < "$results"
python -m pipeline.reclaim --report --requests "$results" < "$pressure"
if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
    echo "by_id=$results" >> "$GITHUB_OUTPUT"
    echo "reclaim=$pressure" >> "$GITHUB_OUTPUT"
fi
