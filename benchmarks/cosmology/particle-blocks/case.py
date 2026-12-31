"""Launch a single live sink and clock case inside its REANA workflow."""
import os
from pathlib import Path
import re
import subprocess
import sys

case, = sys.argv[1:]
if case not in {"shared1", "shared4", "limit1", "limit4", "joint1", "joint4", "mixed1", "mixed4", "retry4"}:
    raise ValueError(case)
ranks = int(case[-1])
mode = "guard" if case == "retry4" else ("serial" if ranks == 1 else "divided")
clock = "joint" if mode == "guard" else case[:-1]
subprocess.run(["tar", "xf", "mpi.tar"], check=True)
lib = Path("lib").resolve()
os.environ.update(LD_LIBRARY_PATH=f"{lib}:{lib}/mpich", UCX_TLS="self,sysv,tcp")
args = ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(ranks),
        "./solver", mode, "--active-" + clock]
run = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
out = run.stdout.decode(errors="replace")
print(out, end="", flush=True)
run.check_returncode()
done = re.findall(rf"COMPLETE mode={mode} rank=(\d+) size={ranks} pid=(\d+)", out)
if sorted(int(i) for i, _ in done) != list(range(ranks)) or len({p for _, p in done}) != ranks:
    raise RuntimeError("missing MPI completion")
if out.count("BOX {") != 4 or out.count("HOLE {") != 3 or out.count("BINS {") != (0 if clock == "shared" else 3):
    raise RuntimeError("missing endpoint")
if clock in {"joint", "limit"} and (out.count("SPECIES {") != 3 or out.count("OFFSETS {") != 3):
    raise RuntimeError("missing particle diagnostics")
print(f"verified {case}")
