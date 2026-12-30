#!/bin/bash
# Read-only reduction of already unpacked archives. No simulation or new tests.
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")"
py=${PYTHON:-python3.12}
c1=../nonlinear-clock/softening/histories/overlap
for folder in "$c1" "$c1/cohorts" ../parent-halo . native isolated; do
    (cd "$folder" && shasum -a 256 -c SHA256SUMS >/dev/null)
    echo "inventory $folder OK"
done
"$py" receipt_index.py | cmp - receipts.tsv
echo "workflow receipt inventory OK"
"$py" "$c1/events.py" "$c1/ledger.json.gz" | cmp - "$c1/events.tsv"
"$py" "$c1/cohorts/summary.py" "$c1/cohorts/results.json.gz" | cmp - "$c1/cohorts/summary.tsv"
"$py" "$c1/cohorts/runtime.py" | cmp - "$c1/cohorts/runtime.json"
"$py" ../parent-halo/table.py ../parent-halo/report.json.gz | cmp - ../parent-halo/targets.tsv
"$py" replay.py | cmp - report.json
"$py" native/replay.py | cmp - native/report.json
echo "tables, archive and native observer reports OK"
if [[ $# == 0 ]]; then exit 0; fi
if [[ $# != 2 || ! -d "$1/full" || ! -d "$2/eps020-s123" ]]; then
    echo "expected absolute paths to unpacked C1 native and late directories" >&2
    exit 2
fi
temp=$(mktemp -d)
trap 'rm -f "$temp/replay.json"; rmdir "$temp"' EXIT
status=0
"$py" "$c1/../full.py" "$1" "$1/middle" > "$temp/replay.json" || status=$?
[[ $status == 1 ]]
gzip -dc "$c1/../full.json.gz" | cmp - "$temp/replay.json"
echo "original C1 failure reproduced (exit 1)"
"$py" "$c1/audit.py" "$1" > "$temp/replay.json"
gzip -dc "$c1/ledger.json.gz" | cmp - "$temp/replay.json"
"$py" "$c1/bridges.py" "$1" "$c1/ledger.json.gz" | cmp - "$c1/bridges.json"
echo "C1 ledger and bridges OK"
"$py" "$c1/cohorts/measure.py" "$1" "$2" > "$temp/replay.json"
gzip -dc "$c1/cohorts/results.json.gz" | cmp - "$temp/replay.json"
echo "C1 cohorts OK"
"$py" ../parent-halo/archive.py "$1" > "$temp/replay.json"
gzip -dc ../parent-halo/report.json.gz | cmp - "$temp/replay.json"
echo "parent catalogue and matches OK"
