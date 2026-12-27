#!/bin/bash
# Single-case reference runner. Keep numerical output in decimal strings.
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1
export LC_ALL=C
printf '%s\n' \
    '53a2e366ac6278fb57b97dffcd9a9e289146d9f18928a8a178452eb3c35b3a19  incidents.jsonl' \
    '2591db05f9a8ec959b8bf277ea26fe4a139d17acfb2c296080ae96a96c9e73ab  reference.py' \
    '692411471621cba99eb9973d2854bf2314335afc24d4cc5e2127d2da67f56351  inputs.py' \
    'b6fe44c39ec05a103c0c9662fd141127d2c9fb1df8d2f1da23b90ed0c2bd1b5d  REVIEW_INPUTS.md' | sha256sum -c -
python3 --version
cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max 2>/dev/null || true
if [[ "$1" == preflight ]]; then
    mkdir fresh
    cp inputs.py fresh/
    python3 -B fresh/inputs.py
    cmp incidents.jsonl fresh/incidents.jsonl
    python3 -B -c '
from pathlib import Path
import collections, json, decimal, sys
if sys.version_info < (3,9): raise RuntimeError("Python too old")
rows = [json.loads(row) for row in Path("incidents.jsonl").read_text().splitlines()]
assert len(rows) == len({row["case"] for row in rows}) == 252
assert collections.Counter(r["branch"] for r in rows) == dict(contact=18,fan=90,shock=72,threshold=36,vacuum=36)
compile(Path("reference.py").read_text(), "reference.py", "exec")
print("PREFLIGHT OK")
'
else
    timeout 285 python3 -B reference.py "$1"
fi
