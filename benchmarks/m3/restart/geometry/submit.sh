#!/bin/bash
set -euo pipefail
umask 077
enqueue() {
    local after=$1 ranks=$2 workers=$3 name=$4 side=$5
    shift 3
    local nodes=2
    local placement=()
    if [ "$name" = serial8 ]; then
        nodes=1
        placement+=(--nodelist="${LARGE_NODE:?}")
    elif [ "$side" = 4 ] && [ "$name" != idle ]; then
        nodes=1
        placement+=(--nodelist="${SMALL_NODE:?}")
    fi
    test ! -e "$name.id"
    local job
    job=$(sbatch --parsable --dependency="afterok:$after" --kill-on-invalid-dep=yes \
        --nodes="$nodes" --ntasks="$ranks" --ntasks-per-node="$((ranks/nodes))" \
        --cpus-per-task="$workers" --mem=16G --time=00:15:00 --exclusive "${placement[@]}" \
        --partition="${PARTITION:?}" --job-name="omh-g-$name" --output="$name-%j.log" job.sh "$@")
    [[ "$job" =~ ^[0-9]+$ ]]
    echo "$job" > "$name.id"
    echo "$name $job"
    last=$job
}

if [ "$1" = controls ]; then
    enqueue "$2" 1 1 serial8 8 serial fresh - -1 fresh
    enqueue "$2" 1 1 serial4 4 serial fresh - -1 fresh
    enqueue "$last" 2 2 small2 4 prefix fresh - -1 fresh
    enqueue "$last" 4 2 small4 4 resume collective small2 3 audit
    enqueue "$last" 4 2 forged4 4 resume forged small2 3 distributed
    enqueue "$last:$(cat serial8.id)" 96 1 idle 4 resume collective small2 4 audit
    enqueue "$last" 8 2 p8 8 prefix fresh - -1 fresh
    enqueue "$last" 96 1 p96 8 prefix fresh - -1 fresh
    enqueue "$last" 96 1 audit96 8 resume collective p8 95 audit
    enqueue "$last" 8 2 audit8 8 resume collective p96 7 audit
elif [ "$1" = pairs ]; then
    last=$2
    for i in 1 2 3; do
        for ranks in 96 8; do
            if [ "$ranks" = 96 ]; then workers=1; from=p8; else workers=2; from=p96; fi
            order="control distributed"
            if [ "$i" = 2 ]; then order="distributed control"; fi
            case $i in
                1) reader=$((ranks-1)) ;;
                2) reader=0 ;;
                3) reader=$((ranks/2)) ;;
            esac
            for method in $order; do
                enqueue "$last" "$ranks" "$workers" "$method$ranks-$i" 8 resume collective "$from" "$reader" "$method"
            done
        done
    done
else
    exit 2
fi
