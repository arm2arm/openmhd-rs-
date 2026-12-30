"""Run one predeclared REANA case with the staged MPICH runtime."""
import os
from pathlib import Path
import re
import subprocess
import sys


ranks, mode = sys.argv[1:]
n = int(ranks)
subprocess.run(["tar", "xf", "mpi.tar"], check=True)
lib = Path("lib").resolve()
os.environ.update(LD_LIBRARY_PATH=f"{lib}:{lib}/mpich", UCX_TLS="self,sysv,tcp")
live = mode not in ("plain", "stars")
driver = "serial" if mode == "stars" else mode
command = ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo", "-n", ranks,
           "./solver", driver]
if live:
    command.append("--live-k08")
result = subprocess.run(command, stderr=subprocess.STDOUT, stdout=subprocess.PIPE)
output = result.stdout.decode(errors="replace")
print(output, end="")
result.check_returncode()
rows = re.findall(rf"COMPLETE mode={driver} rank=(\d+) size={n} pid=(\d+)", output)
if sorted(int(i) for i, _ in rows) != list(range(n)) or len({p for _, p in rows}) != n:
    raise RuntimeError("expected one completion per MPI rank")
if output.count("BOX {") != (2 if mode == "plain" else 4):
    raise RuntimeError("missing endpoint")
if output.count("HOLE {") != (3 if live else 0):
    raise RuntimeError("missing endpoint")
print(f"verified {mode} {n}")
