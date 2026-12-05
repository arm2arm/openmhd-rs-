#!/bin/bash
set -euo pipefail
runtime=$1
manifest=$2
blast=$3
vortex=$4
cd "$runtime"
printf '%s  site.sha256\n' "$manifest" | sha256sum --strict -c -
(cd site; sha256sum --strict -c ../site.sha256 --quiet)
for original in "$blast" "$vortex"; do
    (cd "$original"; sha256sum --strict -c inputs.sha256 --quiet)
    export PYTHONPATH="$runtime/site:$original/input"
    export LC_ALL=C OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
    srun --ntasks=1 --cpus-per-task=1 --cpu-bind=cores --kill-on-bad-exit=1 \
        /usr/bin/python3 -BS - "$runtime/site" <<'PY'
import importlib
import json
import os
from pathlib import Path
import sys
import sysconfig

import numpy

root = Path(sys.argv[1]).resolve()
if not (numpy.__version__ == "1.23.5" and Path(numpy.__file__).resolve().is_relative_to(root)
        and numpy.linalg.norm([3., 4.]) == 5.
        and len(os.sched_getaffinity(0)) == int(os.environ["SLURM_CPUS_PER_TASK"]) == 1):
    raise SystemExit("pinned NumPy and one-CPU Slurm runtime preflight failed")
readers = ["slurm_ct_reference", "review_ct_workspace", "review_athena_refinement"]
for name in readers:
    importlib.import_module(name)
print(json.dumps(dict(job=os.environ["SLURM_JOB_ID"], python=sys.version.split()[0],
                      numpy=numpy.__version__, abi=sysconfig.get_config_var("SOABI"),
                      imports=readers, cpus=1, passed=True), sort_keys=True))
PY
done
