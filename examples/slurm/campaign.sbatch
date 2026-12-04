#!/bin/bash
set -euo pipefail
run_dir=$1
shift
exec python3 -B "$run_dir/source/scripts/slurm_benchmark.py" worker "$run_dir" "$@"
