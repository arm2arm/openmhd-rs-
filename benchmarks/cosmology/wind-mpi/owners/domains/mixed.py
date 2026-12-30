"""Expect collective refusal before argument parsing or file access."""
import os
from pathlib import Path
import subprocess

subprocess.run(["tar", "xf", "mpi.tar"], check=True)
lib = Path("lib").resolve()
os.environ.update(LD_LIBRARY_PATH=f"{lib}:{lib}/mpich", UCX_TLS="self,sysv,tcp")
cmd = ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo",
       "-n", "1", "./solver", "--mpi-profile",
       ":", "-n", "1", "./solver", "--mpi-profile-single-pass"]
run = subprocess.run(cmd, check=False, capture_output=True, timeout=45)
if run.returncode == 0 or b"MPI ranks requested different profiling modes" not in run.stderr+run.stdout:
    raise RuntimeError("profiling modes were not rejected collectively")
print("verified mixed profile refusal")
