"""Audit a zero-duration distributed source import on a real sorted native state."""
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct
import subprocess as sp
import sys
import time

import numpy as np

from cosmic_groups import require
from lineage import components, native, permutation
from measure import ORIGINS
import mpi_runtime

REVISION = "acc862ae9f8e9dd3dbb0ad331ec7825741f3d18d"
MPI_BUILD = "42b8b7052833e2d5fc519e58da0cdaf83cfc2acb670111868ea7b98fdcb7eb84"
A = 1/11
RANKS = 4


def digest(raw):
    return sha256(raw).hexdigest()


def order(side, parent, ids):
    n = side**3
    require(ids is not None and len(ids) == 112+4*n, "missing ID binding")
    require(ids[:16] == struct.pack("<8sQ", b"DXID0001", n)
            and sha256(ids[:-32]).digest() == ids[-32:], "companion checksum")
    require(ids[16:48].hex() == ORIGINS[side] and ids[48:80] == sha256(parent).digest(),
            "companion origin or state")
    index = permutation(np.frombuffer(ids, "<u4", n, 80), n)
    require(np.any(index != np.arange(n)), "identity order at late epoch")
    return index


def install():
    raw = Path("mpi-build.json").read_bytes()
    require(digest(raw) == MPI_BUILD, "verified MPI build")
    build = json.loads(raw)
    require(build["revision"] == REVISION and build["status"] == "finished"
            and all(c["status"] == 0 for c in build["commands"]), "verified MPI recipe")
    data = Path("solver.gz").read_bytes()
    require(digest(data) == build["solver"]["gz"], "MPI solver archive")
    solver = gzip.decompress(data)
    require(digest(solver) == build["solver"]["raw"], "MPI solver")
    Path("cosmic-box-mpi").write_bytes(solver)
    Path("cosmic-box-mpi").chmod(0o755)
    lib = Path("runtime").resolve()
    env = dict(os.environ, RAYON_NUM_THREADS="1", OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", UCX_TLS="self,sysv,tcp")
    env.pop("OPENMHD_FG20_FILE", None)
    env = mpi_runtime.environment(lib, env, wheels=build["wheels"])
    env["LD_LIBRARY_PATH"] = str(lib/"lib/mpich")+":"+env["LD_LIBRARY_PATH"]
    return env


def checkpoint(raw, side, parent, index, state):
    n = side**3
    require(digest(raw[:2016]) == raw[2016:2048].hex(), "checkpoint header")
    require(raw[:32] == struct.pack("<8sdd8s", b"C3part01", 0., 0., b"C3star01"),
            "shared zero-UV checkpoint")
    config = struct.unpack_from("<13d2Q", raw, 32)
    require(config[3:5] == (2/side, .3) and config[9:11] == (.678, .1)
            and config[-2:] == (2*side, 4) and int.from_bytes(raw[152:184], "little") == 17,
            "source configuration")
    require(struct.unpack_from("<4Q", raw, 184) == (RANKS, n, n, 0), "catalogue shape")
    clock = struct.unpack_from("<11d3Q", raw, 216)
    require(clock[:2] == (A, A) and clock[5] == 50 and clock[-3:] == (2, 0, 0), "clock")
    require(not any(raw[328:2016]), "nonempty source ledger or padding")
    offset = 2048

    def pages(width):
        nonlocal offset
        # Both registered grids partition into complete 256-row pages on all ranks.
        require(n % (256*RANKS) == 0, "uneven pages")
        blocks = []
        for _ in range(n//256):
            last = offset + 256*width*8
            page = raw[offset:last]
            require(sha256(raw[2016:2048]+struct.pack("<Q", offset)+page).digest()
                    == raw[last:last+32], "page digest")
            blocks.append(page)
            offset = last+32
        return np.frombuffer(b"".join(blocks), "<f8").reshape(n, width)

    gas = pages(14)
    dm = pages(7)
    require(offset == len(raw), "trailing bytes")
    previous = np.frombuffer(parent, "<f8", 16*n, 48).reshape(n, 16)
    common = gas[:, [0, 1, 2, 3, 7, 8, 9, 4, 10, 11, 12, 13]]
    require(np.array_equal(common, previous[:, :12]) and not np.any(gas[:, 5]),
            "gas transfer or stellar expectation")
    volume = float(abs(gas[:, 6]/previous[:, 15]-1).max())
    require(volume <= 1e-8, "volume change")
    require(dm.tobytes() == parent[48+128*n:], "dark rows or permutation changed")
    phase = dm[index, 1:]
    require(digest(phase.tobytes()) == state["uncompressed"], "imported ID phase")
    labels = components(phase[:, :3], side)
    groups = digest(labels.astype("<u4").tobytes())
    require(groups == state["mapping"]["values_sha256"], "imported component labels")
    return dict(checkpoint=digest(raw), a=clock[0], steps=clock[-2], source_budget_zero=True,
                particle_count=n, dark_sha256=digest(dm.tobytes()), id_phase=digest(phase.tobytes()),
                label_sha256=groups, gas_sha256=digest(common.tobytes()),
                max_relative_volume_change=volume)


def main(side):
    parent = Path("parent.bin").read_bytes()
    ids = Path("parent.ids").read_bytes()
    report = json.loads(Path("native.json").read_bytes())
    state = report["frames"]["1"]
    require(report["restart_equal"] and report["opening_digest"] == ORIGINS[side]
            and state["state"] == digest(parent) and state["ids"] == digest(ids)
            and state["a"] == native(parent, side**3, False)[0] == A, "native receipt")
    index = order(side, parent, ids)
    require(int(np.count_nonzero(index != np.arange(side**3))) == state["rows_moved"],
            "unexpected permutation")
    for bad in (None, ids[:-1]+bytes([ids[-1]^1])):
        try:
            order(side, parent, bad)
        except ValueError:
            pass
        else:
            raise ValueError("unbound sidecar accepted")
    env = install()
    args = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(RANKS), "./cosmic-box-mpi",
            "stars-zero-uv", "--c2-collapsing", "parent.bin", str(A), "0.1", "box", ".678", ".1", "17"]
    then = time.monotonic()
    p = sp.run(args, capture_output=True, text=True, env=env, timeout=600)
    elapsed = time.monotonic()-then
    if p.returncode:
        raise RuntimeError(f"MPI return {p.returncode} {p.stdout[-500:]} {p.stderr[-500:]}")
    ranks = re.findall(r"SOURCE rank=(\d+) size=4 pid=(\d+)", p.stdout)
    require(sorted(int(rank) for rank, pid in ranks) == list(range(RANKS))
            and len({pid for rank, pid in ranks}) == RANKS and "STOPPED" not in p.stdout,
            "rank completion")
    origin = Path("box/c2-origin.txt").read_text()
    stamps = dict(line.split() for line in origin.splitlines())
    require(stamps["sha256"] == digest(parent) and stamps["motion"] == "Collapsing"
            and float(stamps["a"]) == A and int(stamps["steps"]) == state["steps"]
            and int(stamps["repeated"]) == state["repeated"], "C3 parent provenance")
    path, = Path("box").glob("a-*.bin")
    result = checkpoint(path.read_bytes(), side, parent, index, state)
    return dict(result, command=args, source=REVISION, duration_s=elapsed, stdout=p.stdout,
                parent=origin, parent_ids=digest(ids), checkpoint_path=str(path), ranks=RANKS,
                malformed_and_missing_rejected=True)


if __name__ == "__main__":
    print(json.dumps(main(int(sys.argv[1])), indent=2, allow_nan=False))
