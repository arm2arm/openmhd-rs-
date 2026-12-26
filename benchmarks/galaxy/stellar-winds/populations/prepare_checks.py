"""Prepare one self-contained REANA workspace per unit check. Do not execute locally."""
import ast
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tarfile

HERE = Path(__file__).resolve().parent
PARENTS = ["dust", "sightlines", "starlight", "drawing", "light", "measure"]
CHECKS = ["__init__", "catalogue", "nebular", "spectra", "test_populations"]


def prepare(dest):
    image = re.search(r"^IMAGE = '([^']+)'",
                      (HERE.parents[3]/"scripts/reana_cases.py").read_text(), re.M)[1]
    suite = ast.parse((HERE/"test_populations.py").read_text())
    cases = sorted(n.name for n in ast.walk(suite)
                   if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"))
    files = [HERE/f"{m}.py" for m in CHECKS]
    files += [HERE.parent/f"{m}.py" for m in PARENTS]
    files.append(HERE.parents[1]/"bar"/"orbits.py")
    dest.mkdir(parents=True, exist_ok=False)
    for case in cases:
        d = dest/case.removeprefix("test_")
        d.mkdir()
        with tarfile.open(d/"code.tar", "w") as a:
            for path in files:
                a.add(path, arcname=str(path.relative_to(HERE.parents[1])))
        digest = sha256((d/"code.tar").read_bytes()).hexdigest()
        script = f"""set -eu
echo '{digest}  code.tar' | sha256sum -c -
tar xf code.tar
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
(
  set -e
  date -u
  uname -m
  python3 -B -c 'import numpy, scipy, platform; print(platform.python_version(), numpy.__version__, scipy.__version__)'
  for f in /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max; do
    if test -r "$f"; then cat "$f"; fi
  done
  sha256sum bar/*.py stellar-winds/*.py stellar-winds/populations/*.py
  cd stellar-winds
  python3 -B -m unittest -v populations.test_populations.Checks.{case}
) > receipt 2>&1
cat receipt
"""
        (d/"check.sh").write_text(script)
        step = dict(name="population-check", environment=image,
                    compute_backend="kubernetes", kubernetes_memory_limit="1Gi",
                    kubernetes_cpu_request="1", kubernetes_cpu_limit="1", commands=["bash check.sh"])
        spec = dict(version="0.9.0", inputs=dict(files=["code.tar", "check.sh"]),
                    workflow=dict(type="serial", specification=dict(steps=[step])),
                    outputs=dict(files=["receipt"]))
        (d/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
