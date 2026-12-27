#!/usr/bin/env bash
# The current tree always gets a fresh CLI, parser bridge and passage scanner.
set -euo pipefail
blood check
blood test
blood build app.main --release -o blood-multipart
python -m unittest ci.test_replay
python -m unittest discover -s parity
python parity/check.py ./blood-multipart
python -m unittest test_server test_workers test_load test_dashboard
sh native/build.sh
sh search/build_split.sh
python -m unittest pipeline.test_worker
python -m unittest pipeline.test_gateway pipeline.test_parity
python -m pipeline.gateway --report < pipeline/gateway.jsonl
python -m unittest discover -s native -t .
python -m ci.smoke
python -m unittest formats.test_pressure
for parser in python blood; do
    MALLOC_ARENA_MAX=2 python -m formats.pressure "$parser" stream 8
done
python -m unittest framework.test_protocol formats.test_fixtures formats.test_report \
    formats.test_workload formats.test_trace.TraceTests.test_saved_trace_matches_http
for parser in python blood; do
    export PARSER=$parser
    python -m unittest framework.test_app formats.test_ingest formats.test_burst
    python -m unittest discover -s search
done
# Rebuild and refresh must return identical source spans with either splitter.
python -m search.reuse --smoke
python -m search.policy --smoke
python -m search.rank_report search/dev.jsonl search/test.jsonl
python -m search.answer_report < search/answers.jsonl
python -m search.cross_report < search/crossed.jsonl
python -m search.cutoff --report < search/cutoff.jsonl
python -m search.adaptive --report < search/adaptive.jsonl
# Fail on incorrect bytes or buffering, never on a noisy speed ratio.
sh native/boundaries.sh | python -m native.boundary.report
sh native/boundaries.sh --prefix | python -m native.boundary.report --prefix
sh ci/compiler.sh
sh postings/check.sh
python -m unittest postings.test_encoder
python -m postings.encode_bench --smoke
bash pipeline/unseen.sh
bash pipeline/no_answer.sh
python -m unittest pipeline.test_reader_cases pipeline.test_unanswerable
PYTHONPATH=sdk/src python -m unittest pipeline.test_reader_trace
PYTHONPATH=sdk/src python -m unittest pipeline.test_select
PYTHONPATH=sdk/src python -m unittest pipeline.test_reader_timing
bash sdk/check.sh --new-wiki
python -m unittest pipeline.test_unseen
python -m pipeline.unseen --report < pipeline/unseen.jsonl
PYTHONPATH=sdk/src python -m unittest pipeline.test_cache
PYTHONPATH=sdk/src python -m pipeline.cache_bench --smoke
PYTHONPATH=sdk/src python -m unittest pipeline.test_shelf pipeline.test_stress_report
python -m pipeline.stress --report < pipeline/local_stress.jsonl
python -m unittest pipeline.test_queue
for file in pipeline/queued-{control,single}.jsonl; do
    python -m pipeline.stress --report < "$file"
done
PYTHONPATH=sdk/src python -m pipeline.adaptive_new --report < pipeline/adaptive_new.jsonl
PYTHONPATH=sdk/src python -m unittest pipeline.test_snapshots
python -m unittest pipeline.test_id_report
python -m unittest pipeline.test_reclaim
