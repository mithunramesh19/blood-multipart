#!/usr/bin/env bash
# Run inside the archived PR, where only that revision's tests are available.
set -euo pipefail
n=$1
probes="$(dirname "$0")/smoke.py"
if (( n >= 2 && n <= 10 )); then
    blood test
    if (( n == 10 )); then
        blood build app.main --release -o blood-multipart
    else
        blood build --release -o blood-multipart
    fi
fi
case "$n" in
    1) python -m unittest discover -s parity; python parity/check.py --oracle-only ;;
    2) python reference/parity/check.py ./blood-multipart ;;
    3) python -c 'import bench, tempfile
with tempfile.TemporaryFile() as f:
    bench.verify(f, bench.fixture(f, 1), bench.commands(bench.BOUNDARY))' ;;
    4) python -m unittest test_server ;;
    5) python -m unittest test_workers ;;
    6|8) python -m unittest test_load ;;
    7) python -m unittest test_dashboard ;;
    9) python -m unittest test_workers test_load; python - Probes.test_tcp < "$probes" ;;
    10) python parity/check.py ./blood-multipart ;;
    11) python -m unittest framework.test_protocol ;;
    12|30) sh native/build.sh; python -m unittest native.test_native ;;
    13|16|17|20|22|23|29|32)
        sh native/build.sh
        for parser in python blood; do
            export PARSER=$parser
            case "$n" in
                13) python -m unittest framework.test_app ;;
                16) python -m unittest formats.test_burst ;;
                17) python -m unittest formats.test_ingest ;;
                20) python -m unittest search.test_benchmark search.test_index ;;
                22) for limit in 1 4; do SPOOL_MIB=$limit python -m unittest batches.test_app; done ;;
                23) python -m unittest search.test_burst ;;
                29) python -m unittest search.test_answer search.test_reader search.test_answer_report ;;
                32) python -m unittest search.test_cutoff
                    python -m search.cutoff --report < search/cutoff.jsonl ;;
            esac
        done
        if (( n == 22 )); then python -m unittest batches.test_report batches.test_run; fi ;;
    14) python -m unittest formats.test_fixtures formats.test_report formats.test_workload ;;
    15) sh native/build.sh
        python -m unittest formats.test_trace.TraceTests.test_saved_trace_matches_http
        python - Probes.test_storage < "$probes" ;;
    18) python -m unittest search.test_chunks ;;
    19) python -m unittest search.test_embeddings ;;
    21) sh native/build.sh
        python -m unittest search.test_report search.test_benchmark
        PARSER=blood python -m unittest search.test_benchmark ;;
    24) python -m unittest search.test_chunks search.test_paired ;;
    25) python -m unittest search.test_quality ;;
    26) python -m unittest search.test_lexical ;;
    28) python -m unittest search.test_heldout search.test_rank_report ;;
    31) sh search/build_split.sh; python -m unittest search.test_blood_split search.test_cross_report ;;
    33) python -m unittest ci.test_replay ;;
    34) sh native/build.sh; python -m unittest native.test_boundaries ;;
    35) sh native/build.sh; python -m unittest native.test_prefix ;;
    *) echo "No check for PR $n" >&2; exit 1 ;;
esac
