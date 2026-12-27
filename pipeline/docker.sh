#!/usr/bin/env bash
set -euo pipefail
name="blood-answer-$$"
common=(--network "$name" --read-only --tmpfs /tmp:rw,nosuid,nodev --cap-drop ALL)
docker network create --internal "$name" >/dev/null
cleanup() {
    docker rm -f "$name" >/dev/null || true
    docker network rm "$name" >/dev/null
}
trap cleanup EXIT
docker run -d --name "$name" --network-alias reader "${common[@]}" blood-answer:local pipeline.worker --host 0.0.0.0 >/dev/null
docker run --rm "${common[@]}" blood-answer:local pipeline.gateway --worker http://reader:8080 --smoke
