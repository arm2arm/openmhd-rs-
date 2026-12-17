#!/bin/bash
set -euo pipefail
umask 077
# All arguments except the first three describe the application run.
enqueue() {
    local after=$1 ranks=$2 workers=$3 name=$4 side=$5
    shift 3
    local nodes=2
    local placement=()
    if [ "$side" = 4 ]; then
        nodes=1
        placement+=(--nodelist="${SMALL_NODE:?}")
    fi
    test ! -e "$name.id"
    local job
    job=$(sbatch --parsable --dependency="afterok:$after" --kill-on-invalid-dep=yes \
        --nodes="$nodes" --ntasks="$ranks" --ntasks-per-node="$((ranks/nodes))" \
        --cpus-per-task="$workers" --mem=16G --time=00:15:00 --exclusive "${placement[@]}" \
        --partition="${PARTITION:?}" --job-name="omh-r-$name" --output="$name-%j.log" job.sh "$@")
    [[ "$job" =~ ^[0-9]+$ ]]
    echo "$job" > "$name.id"
    echo "$name $job"
    last=$job
}

if [ "$1" = small ]; then
    enqueue "$2" 1 1 serial4 4 serial fresh - -1
    enqueue "$last" 2 2 small2 4 prefix fresh - -1
    enqueue "$last" 4 2 small4 4 resume collective small2 3
    enqueue "$last" 4 2 forged4 4 resume forged small2 3
    enqueue "$last" 4 2 absent4 4 resume absent small2 4
elif [ "$1" = paired ]; then
    enqueue "$2" 96 1 full96 8 full fresh - -1
    enqueue "$last" 8 2 p8 8 prefix fresh - -1
    enqueue "$last" 96 1 p96 8 prefix fresh - -1
    for i in 1 2 3; do
        for ranks in 96 8; do
            if [ "$ranks" = 96 ]; then workers=1; from=p8; else workers=2; from=p96; fi
            order="old collective"
            if [ "$i" = 2 ]; then order="collective old"; fi
            for method in $order; do
                reader=-1
                if [ "$method" = collective ]; then
                    case $i in
                        1) reader=$((ranks-1)) ;;
                        2) reader=0 ;;
                        3) reader=$((ranks/2)) ;;
                    esac
                fi
                enqueue "$last" "$ranks" "$workers" "$method$ranks-$i" 8 resume "$method" "$from" "$reader"
            done
        done
    done
else
    exit 2
fi
