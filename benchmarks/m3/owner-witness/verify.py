"""Check every owner-held field and rate cut against the writer control."""
from importlib import import_module
import hashlib
import json
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "benchmarks/m3"))
cells = import_module("operator-cells.verify")
rings, require = cells.rings, cells.require
CONTROL = "83db913e8d083fb9f91b4ee679db67b061c44d3c"
OWNED = "898dfad65568327552c45c646eaf4b2dbf8b8a6c"
ARCHIVE = ROOT / "tests/reference/m3_owner_witness" / OWNED[:10] / "openmpi.tar.xz"
SHA = "0475aa03635cfed3c448b14c18c57700f1e102b7d415b0957c749a5e1be03bda"
STEPS = [2, 6, 10, 14]


def census(before, after, rank, side):
    n, peers = side**3, side - 1
    writer = rank == 0
    require(before["CLOSEGAS"] == after["CLOSEGAS"], "changed owner or gas stencil")
    require("CELLBLOCKS" not in before, "wrong control")
    for log in (before, after):
        for key in ("CLOSEGAS", "CLOSEFIELD", "WRITERRATES"):
            require([int(r[0]) for r in log[key]] == STEPS, "missing or stale close")
    require([int(r[0]) for r in after["CELLBLOCKS"]] == STEPS, "missing cell intervals")
    for j, step in enumerate(STEPS):
        _, total, own, gas, review, union, retained = map(int, after["CLOSEGAS"][j])
        require(total == n and own == retained and own <= gas <= union <= n
                and review == n // side, "closing coverage")
        for log in (before, after):
            dense = writer and log is before
            field = [step, n, own, n if dense else union, n if dense else own, own]
            require(list(map(int, log["CLOSEFIELD"][j])) == field, "field storage")
            rows = own if log is after else (n if writer else 0)
            received = 128 * peers + 64 * (n-own) if dense else 0
            rates = [step, own, rows, n, received, 200 * peers]
            require(list(map(int, log["WRITERRATES"][j])) == rates, "rate storage")
        _, rounds, peak, packed, remote = map(int, after["CELLBLOCKS"][j])
        require(rounds == n // 32 and 0 <= peak <= 32, "cell interval width")
        require(peak == 32 if writer else peak <= own, "peak rows")
        require(packed == 88 * peak + 128 * (side if writer else 1), "peak packet bytes")
        require(remote == (128 * peers * rounds + 88 * (n-own) if writer else 0), "remote bytes")
        yield own, union, packed


def verify(archive):
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == SHA, "archive checksum")
    with tarfile.open(archive, "r:xz") as bundle:
        data = {m.name: bundle.extractfile(m).read() for m in bundle}
    meta = json.loads(data["manifest.json"])
    require(meta["control"]["source"] == CONTROL and meta["packed"]["source"] == OWNED, "source")
    jobs = [job["job"] for build in meta.values() for job in build["jobs"].values()]
    require(len(jobs) == len(set(jobs)) == 13, "job coverage")
    require(len(meta["packed"]["jobs"]["fault4"]["nodes"]) == 4, "fault rank count")
    for rank in range(4):
        lines = data[f"packed/fault4/{rank}.txt"].decode().splitlines()
        require(len(lines) == 14 and all(line.split()[1] == str(rank) for line in lines)
                and f"CELLFAULTS {rank} late-field rollback retry" in lines
                and f"SLOPEFAULTS {rank} finite missing close opening rollback retry" in lines
                and f"LLOYDFAULTS {rank} checksum missing owner generation receipt witness rollback retry"
                in lines, "rollback receipts")
    for side in (4, 8):
        old_history, old, baseline = rings.case(data, meta, "control", side)
        history, new, pairs = rings.case(data, meta, "packed", side)
        # Last history entry is received bytes per rank, which this route changes.
        require(history[:-1] == old_history[:-1] and pairs == baseline, "changed work or physics")
        images = {mode: rings.compare(data[f"control/{mode}{side}/checkpoint"],
                                      data[f"packed/{mode}{side}/checkpoint"],
                                      meta["control"]["binary"], meta["packed"]["binary"])
                  for mode in ("serial", "prefix", "restart")}
        cuts = []
        for rank in range(side):
            logs = [rings.trace(data, f"{label}/restart{side}", rank, 14)
                    for label in ("control", "packed")]
            for log in logs:
                cells.cell_counts(log, side, False)
            cuts.append(list(census(*logs, rank, side)))
        for close in zip(*cuts):
            require(sum(own for own, _, _ in close) == side**3, "missing owner")
        own, union, packed = map(max, zip(*cuts[0]))
        yield dict(side=side, control=old, owned=new, matching_bytes=images,
                   writer_rows=[side**3, own], writer_field_halo=[side**3, union],
                   writer_array_bytes=[80*side**3, 80*own], peak_cell_packets=packed)


if __name__ == "__main__":
    print(json.dumps(list(verify(ARCHIVE)), allow_nan=False, indent=2))
