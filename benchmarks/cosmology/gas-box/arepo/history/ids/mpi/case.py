"""Run one registered case in an isolated REANA working directory."""
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import sys


def require(ok, label):
    if not ok:
        raise RuntimeError(label)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def files():
    return {p.name: digest(p) for p in sorted(Path(".").iterdir())
            if p.name.endswith((".bin", ".ids", ".txt", ".tsv", ".part"))}


ranks, expect, *args = sys.argv[1:]
n = int(ranks)
command = ["./solver", *args]
if n > 1:
    subprocess.run(["tar", "xf", "mpi.tar"], check=True)
    lib = Path("lib").resolve()
    os.environ["LD_LIBRARY_PATH"] = f"{lib}:{lib}/mpich"
    os.environ["UCX_TLS"] = "self,sysv,tcp"
    command = ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo",
               "-l", "-n", ranks, *command]
before = files()
result = subprocess.run(command, stderr=subprocess.STDOUT, stdout=subprocess.PIPE)
output = result.stdout.decode(errors="replace")
print(output, end="")
print("exit", result.returncode)
after = files()
for name, value in after.items():
    print(value, name)

if expect == "world":
    require(result.returncode == 0, "collective failed")
    rows = re.findall(r"world=3 rank=(\d+) pid=(\d+) sum=7 support=\d+", output)
    require(sorted(int(i) for i, _ in rows) == [0, 1, 2] and
            len({pid for _, pid in rows}) == 3, "rank or PID mismatch")
elif expect == "motion":
    require(result.returncode == 0 and "test result: ok. 1 passed" in output, "motion")
elif expect in ("63", "64", "65"):
    require(result.returncode == 0, "driver exit")
    marker = f" in {expect} steps,"
    require(output.count(marker) == n, "completion count")
    if n > 1:
        labels = re.findall(r"\[(\d+)\]\s*COMPLETE", output)
        require(sorted(map(int, labels)) == list(range(n)), "rank labels")
    if expect == "63":
        require(all(after.get(k) == v for k, v in before.items()), "restart altered")
    else:
        snapshot = "a-" + args[3] + ".bin"
        require(after[snapshot] == after["restart.bin"], "native mismatch")
        if "--dark-ids" in args:
            require(after[snapshot+".ids"] == after["restart.bin.ids"], "companion mismatch")
        else:
            require(not any(k.endswith(".ids") for k in after), "unexpected IDs")
else:
    require(result.returncode != 0 and expect in output and "rank " in output, "wrong error")
    require(before == after, "rejected restart changed files")
print("verified", expect)
