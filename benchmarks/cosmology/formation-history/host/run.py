"""Run one registered MPI continuation and retain its native checkpoint and tables."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from struct import unpack_from
import subprocess
import sys
import zipfile

from parent import COUNT, DARK_OFFSET, DIGEST, require

FOLDER = Path("box")
# (MPI ranks, particle eta or shared, endpoint)
CASES = dict(transfer=(16, .001, "0.5"), prefix=(8, .001, "0.5005"),
             shared=(16, None, "0.501"), adaptive=(16, .001, "0.501"),
             refined=(16, .00025, "0.501"), resume=(16, .001, "0.501"),
             z4transfer=(8, .001, "0.2"), z4shared=(8, None, "0.205"),
             z4adaptive=(8, .001, "0.205"), z4refined=(8, .00025, "0.205"))
Z4 = "ad00da80139ff88a8ec16dd4b2630e0c45b5b96e21e17953e176166f99f173f8"


def epochs(case):
    return (.2, .202, Z4) if case.startswith("z4") else (.5, .5005, DIGEST)


def command(case, anchor):
    n, eta, end = CASES[case]
    _, seed, _ = epochs(case)
    args = ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(n),
            "./solver", "--mpi-profile-single-pass", "stars-zero-uv",
            "--c2-collapsing", "parent.bin", end, "1", str(FOLDER), "0.678", "0.1", "17",
            "--k08-bh", str(seed), str(anchor), "245", "--wind-fraction", "0.25",
            "--wind-loading", "2"]
    return args + ([] if eta is None else ["--particle-blocks", str(eta), "8"])


def transfer(raw, data, n, anchor, case="transfer"):
    """Compare every C3 owner row to the input. All ranges end on page boundaries."""
    from cosmic_groups import snapshot
    meta, counts = snapshot(data)
    a, seed, _ = epochs(case)
    require(meta == dict(a=a, box_mpc_h=50., h=.678, ranks=n, steps=0) and
            len(counts["dark"]) == len(counts["gas"]) == COUNT and
            not counts["bh"] and not counts["stars"], "initial state")
    fields = unpack_from("<8sQdd8sddQ8sdd", data)
    require(fields == (b"C3part03", 2, .001, 8., b"C3k08v01", seed, 245., anchor,
                       b"C3wind01", .25, 2.), "clock and sources")
    controls = unpack_from("<13d2Q", data, 88)
    require(controls[3:5] == (.03125, .3) and controls[9:11] == (.678, .1)
            and controls[13:] == (128, 4) and int.from_bytes(data[208:240], "little") == 17,
            "accuracy and stellar settings")
    state = unpack_from("<11d3Q", data, 272)
    require(state[0:2] == (a, a) and state[2] > 0 and state[3] == 0
            and state[11:] == (2, 0, 0) and not any(data[384:2016]),
            "initial source and motion state")
    require(COUNT % (1024*n) == 0, "aligned partitions")
    pos, vmax = 2048, 0.
    for i in range(COUNT):
        old = 48+128*i
        row = data[pos:pos+120]
        # sites, mass, momentum, energy, four conserved tracers
        require(row[:32]+row[56:80]+row[32:40]+row[80:112] == raw[old:old+96]
                and row[40:48] == row[112:120] == bytes(8), f"gas {i}")
        v, = unpack_from("<d", raw, old+120)
        actual, = unpack_from("<d", row, 48)
        require(abs(actual/v-1) <= 1.e-8, f"volume {i}")
        vmax = max(vmax, abs(actual/v-1))
        pos += 120+32*((i+1) % 256 == 0)
    for i in range(COUNT):
        old = DARK_OFFSET+56*i
        require(data[pos:pos+56] == raw[old:old+56], f"dark {i}")
        pos += 56+32*((i+1) % 256 == 0)
    require(pos == len(data), "extra rows")
    return dict(gas=COUNT, dark=COUNT, threshold_kg_m3=state[2], max_volume_error=vmax,
                snapshot=sha256(data).hexdigest())


def unpack(folder, path):
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            require(name in ("restart.bin", "c2-origin.txt") or
                    re.fullmatch(r"(history|births-rank-[0-9]{6}|sources|holes|winds)\.tsv", name),
                    "archive filename")
            (folder/name).write_bytes(z.read(name))


def run(case):
    n, _, end = CASES[case]
    raw = Path("parent.bin").read_bytes()
    parent = json.loads(Path("parent.json").read_bytes())
    a, _, checksum = epochs(case)
    require(sha256(raw).hexdigest() == parent["parent"] == checksum and parent["a"] == a,
            "wrong input")
    initial = f"a-{a}.bin"
    initial_only = case.endswith("transfer")
    anchor = parent["anchor"]
    FOLDER.mkdir()
    if case == "resume":
        unpack(FOLDER, "previous.zip")
        print("RESUME", sha256((FOLDER/"restart.bin").read_bytes()).hexdigest())
    subprocess.run(["tar", "xf", "mpi.tar"], check=True)
    lib = Path("lib").resolve()
    os.environ.update(LD_LIBRARY_PATH=f"{lib}:{lib}/mpich", UCX_TLS="self,sysv,tcp")
    args = command(case, anchor)
    print("COMMAND", json.dumps(args), flush=True)
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = p.stdout.decode(errors="replace")
    print(text, end="", flush=True)
    p.check_returncode()
    ranks = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
    require(sorted(int(i) for i, _ in ranks) == list(range(n)) and
            len({pid for _, pid in ranks}) == n and "STOPPED" not in text, "MPI completion")
    origin = (FOLDER/"c2-origin.txt").read_text()
    require(origin.startswith(f"sha256 {checksum}\nmotion Collapsing\na {a}\n"), "origin")
    print("ORIGIN", json.dumps(origin))
    if initial_only or case.endswith("adaptive"):
        report = transfer(raw, (FOLDER/initial).read_bytes(), n, anchor, case)
        print("TRANSFER", json.dumps(report, sort_keys=True))
    files = {f.name: sha256(f.read_bytes()).hexdigest() for f in FOLDER.iterdir()}
    require(not any(f.endswith(".part") for f in files), "incomplete publication")
    if not initial_only:
        require(files["restart.bin"] == files["a-"+end+".bin"], "published endpoint")
    print("FILES", json.dumps(files, sort_keys=True))
    path = Path("state.zip")
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=2) as z:
        for name in sorted(files):
            if name == "restart.bin" or name.endswith((".tsv", ".txt")) or (
                    initial_only and name == initial):
                z.write(FOLDER/name, name)
    print("OUTPUT", path.name, sha256(path.read_bytes()).hexdigest(), path.stat().st_size)
    print("verified", case)


if __name__ == "__main__":
    run(*sys.argv[1:])
