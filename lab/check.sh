#!/usr/bin/env bash
# Run from the repository root after installing the selected dependencies.
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
case "${1:-local}" in
    local)
        sh native/build.sh
        python -m unittest native.test_borrow native.test_streams
        sh ci/compiler.sh
        bash lab/check.sh databases
        bash lab/check.sh service
        ;;
    databases)
        sh ci/db.sh
        python -m unittest search.test_publish
        python -m search.publish --smoke | python -m search.publish --report
        python -m search.publish --report < search/publish.jsonl
        ;;
    service)
        env -u PYTHONPATH sh service/smoke.sh
        ;;
    docker)
        bash lab/image.sh
        docker run --rm --network none --read-only blood-lab:local --smoke |
            python -m native.streams --report
        ;;
    answers)
        bash lab/kind.sh answers
        ;;
    kind)
        bash lab/kind.sh
        ;;
    *)
        echo 'Usage: bash lab/check.sh [local|databases|service|docker|kind|answers]' >&2
        exit 2
        ;;
esac
