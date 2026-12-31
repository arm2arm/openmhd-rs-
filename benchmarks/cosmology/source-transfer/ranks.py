"""ST2. Launch with the repository's REANA MPICH runtime and pinned wheel."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

from transfer import checkpoint, commit, digest, encode, initial, require, restore, worker

WHEEL = "0a8332884626994d9ef48da233dc7a0355f4868dd7ff59f078d5813a2935b930"


def agree(comm, state):
    fingerprints = comm.allgather(digest(state))
    require(len(set(fingerprints)) == 1, "disagreement after collective")
    return fingerprints[0]


def exchange(comm, state, fault):
    step = state["step"]
    local = [c for c in state["cells"] if (c["id"] + step) % min(3, comm.size) == comm.rank]
    if fault and comm.rank == 1:
        local[-1] = dict(local[-1], cold=-1.)
    try:
        constants, rows = worker(state["a"], state["target"], step, local)
        require(constants == state["constants"], "different physics")
    except subprocess.CalledProcessError:
        rows = None
    batches = comm.allgather(rows)
    failed = [r for r, batch in enumerate(batches) if batch is None]
    if fault:
        require(failed == [1], "expected rejection only on rank one")
        return None
    require(not failed, "failed source")
    require(list(map(len, batches)) == ([4, 4, 4, 0] if comm.size == 4 else [6, 6]),
            "partition")
    rows = sorted((row for batch in batches for row in batch), key=lambda r: r["id"])
    return commit(state, rows)


def rank(case, size):
    from mpi4py import MPI
    comm = MPI.COMM_WORLD
    require(comm.size == size and MPI.get_vendor() == ("MPICH", (4, 3, 2)), "MPI runtime")
    require(comm.allgather(comm.rank) == list(range(size)), "rank sequence")
    if case == "preflight":
        require(comm.bcast("owner" if comm.rank == size-1 else None, root=size-1) == "owner",
                "broadcast")
        if comm.rank == 0:
            print("MPI transport passed", size)
        return
    path = Path("mpi-midpoint.json")
    if size == 4:
        state = comm.bcast(initial(case) if comm.rank == 0 else None, root=0)
    else:
        blob = comm.bcast(path.read_bytes() if comm.rank == 1 else None, root=1)
        state = restore(blob)
        require(state["case"] == case and state["step"] == 2, "wrong restart")
    stamps = [agree(comm, state)]
    rejected = 0
    while state["step"] < 4:
        if size == 4 and state["step"] == 2:
            if comm.rank == 3:
                path.write_bytes(checkpoint(state))
            comm.Barrier()
            require(exchange(comm, state, True) is None, "rejection")
            require(agree(comm, state) == stamps[-1], "changed on retry")
            rejected += 1
        state = exchange(comm, state, False)
        stamps.append(agree(comm, state))
    if comm.rank == 0:
        print(encode(dict(size=size, case=case, digests=stamps, rejected=rejected)).decode())


def run(case):
    from mpi_runtime import environment
    env = environment("/tmp/mpi-st2", os.environ)
    wheel = Path("mpi4py.whl")
    require(hashlib.sha256(wheel.read_bytes()).hexdigest() == WHEEL, "wheel")
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall("bindings")
    env["PYTHONPATH"] = str(Path("bindings").resolve()) + os.pathsep + str(Path.cwd())
    for size in (4, 2):
        p = subprocess.run(["mpiexec", "-n", str(size), sys.executable, "-B", "-m",
                            "mpi4py", __file__, case, str(size)], env=env, text=True,
                           timeout=240, capture_output=True)
        if p.returncode:
            raise RuntimeError(p.stderr + p.stdout)
        if size == 4 and case != "preflight":
            require('InvalidInput("gas cell")' in p.stderr, "missing source refusal")
        print(p.stdout.strip())


if __name__ == "__main__":
    if len(sys.argv) == 2:
        run(sys.argv[1])
    else:
        rank(sys.argv[1], int(sys.argv[2]))
