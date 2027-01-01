"""One REANA job for a matched fixed-epoch K08 measurement. Compare with the lattice prediction."""
import gzip
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import subprocess
import sys


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def need(ok, what):
    if not ok:
        raise ValueError(what)


def run(plan):
    import mpi_runtime
    need(len(os.sched_getaffinity(0)) >= plan["ranks"], "resources")
    build = json.loads(Path("build.json").read_bytes())
    need(build["mpi"] and build["status"] == "finished" and
         all(c["status"] == 0 for c in build["commands"]) and
         build["revision"] == plan["source"] and
         digest(Path("solver.gz")) == build["solver"]["gz"], "build")
    exe = Path("seed-cap-mpi")
    exe.write_bytes(gzip.decompress(Path("solver.gz").read_bytes()))
    exe.chmod(0o700)
    need(digest(exe) == build["solver"]["raw"], "binary")
    env = dict(os.environ, RAYON_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", UCX_TLS="self,sysv,tcp")
    root = Path("mpi").absolute()
    env = mpi_runtime.environment(root, env, wheels=build["wheels"])
    env["LD_LIBRARY_PATH"] = str(root/"lib/mpich")+":"+env["LD_LIBRARY_PATH"]
    args = [str(plan["side"])]
    ranks = plan["ranks"]
    cmd = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(ranks),
           "./seed-cap-mpi", *args]
    proc = subprocess.run(cmd, capture_output=True, timeout=800, env=env)
    Path("log").write_bytes(proc.stdout+proc.stderr)
    if proc.returncode:
        print(proc.stderr[-1600:].decode(errors="replace"))
        raise RuntimeError("MPI failed")
    lines = proc.stdout.decode().splitlines()
    need(lines.count("CASE "+" ".join(args+[str(ranks)])) == 1 and
         sorted(s for s in lines if s.startswith("PASSED ")) ==
         [f"PASSED {i}" for i in range(ranks)], "rank coverage")
    def read(key):
        row, = [line for line in lines if line.startswith(key+" ")]
        return json.loads(row.split(" ", 1)[1])

    history, balance = read("HISTORY"), read("BALANCE")
    need(2 <= len(history) <= 64 and len(balance) == 3 and
         all(len(row) == 7 for row in history) and
         all(isfinite(x) for row in history+[balance] for x in row), "history")
    grid = json.loads(Path("kernel.json").read_bytes())["grids"][str(plan["side"])]
    first, second = history[:2]
    expected = min(.002, grid["capacity"])
    errors = dict(seed=first[2]/expected-1,
                  density=second[1]/first[1]/grid["density_ratio"]-1,
                  radius=max(abs(r[0]/grid["radius_kpc_h"]-1) for r in history))
    onset = len(history)-1
    complete = (all(r[2] > 0 and r[4:] == [0, 0, 0] for r in history[:-1]) and
                all(r[3] < .002 for r in history[:-2]) and history[-2][3] == .002 and
                history[-1][2] == 0 and all(x > 0 for x in history[-1][4:]))
    passed = (complete and (onset == 1) == grid["full_seed"] and
              max(map(abs, errors.values())) <= 1e-10 and max(map(abs, balance)) <= 1e-9)
    return dict(plan=plan, log=digest(Path("log")), binary=digest(exe),
                values=dict(history=history, balance=balance),
                audit=dict(passed=passed, errors=errors, assembly_calls=onset if complete else None))


if __name__ == "__main__":
    path = Path("plan.json")
    need(digest(path) == sys.argv[1], "plan")
    plan = json.loads(path.read_bytes())
    need(all(digest(Path(f)) == h for f, h in plan["inputs"].items()), "staging")
    report = run(plan)
    out = Path("result.json")
    out.write_text(json.dumps(report, allow_nan=False, sort_keys=True, indent=2)+"\n")
    print("Verified", digest(out))
