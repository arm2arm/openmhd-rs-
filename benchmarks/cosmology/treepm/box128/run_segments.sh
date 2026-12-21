#!/bin/bash
# Run in a new scratch directory. All inputs must use absolute paths.
# Arguments: driver initial.csv end-epochs.txt positive-worker-count deadline-unix-time
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
solver=$1
data=$2
epochs=$3
workers=$4
stop=$5
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export RAYON_NUM_THREADS="$workers"
start=0.015625
i=0
prior=()
echo "47bf5ff4615bc96c91deba8f7d54ba794fc0b49187660829ed0c3f8a43969aca  $data" | sha256sum --strict -c --quiet
while read -r end; do
    i=$((i+1))
    dir=$(printf 'part-%03d' "$i")
    remaining=$((stop-$(date +%s)))
    if (( remaining < 600 )); then echo "STOP time budget before $dir"; exit 75; fi
    if (( i > 1 )); then (cd "$last"; sha256sum --strict -c --quiet result.sha256); fi
    mkdir "$dir"
    echo "BEGIN $dir $start $end $(date -u +%FT%TZ)"
    (
        cd "$dir"
        echo "$end" > epoch.txt
        timeout --kill-after=30s "$remaining" /usr/bin/time -f 'elapsed=%e rss=%M user=%U sys=%S cpu=%P' -o timing.log \
            "$solver" --threads "$workers" --treepm-quadrupole 0.0078125 0.3 --tree-lanes 144 \
            --block-step 0.005 8 "$data" 50 256 0.308 100 43.0187083681447 "$start" 0.005 epoch.txt run
        sync run/particles-*.csv
        python3 -B "$here/verify_segment.py" run "$end" "${prior[@]}" > audit.json
        sha256sum run/* timing.log epoch.txt audit.json > stage.sha256
        sync stage.sha256 audit.json
        sha256sum --strict -c --quiet stage.sha256
        mv stage.sha256 result.sha256
        cat timing.log audit.json
    ) </dev/null
    last="$PWD/$dir"
    data="$last/run/particles-0001.csv"
    prior=("$last/audit.json")
    start=$end
    echo "VERIFIED $dir $start $(date -u +%FT%TZ)"
done < "$epochs"
test "$i" -gt 0
echo "FINISHED $i $start"
