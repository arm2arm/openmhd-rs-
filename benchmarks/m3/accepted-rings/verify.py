"""Replay the two-node incidence and native restart comparison."""
import hashlib
import json
import math
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "benchmarks/m4/moving-bins/owners/scaling/compact"))
from compare_checkpoints import compare, require

CONTROL = "0e2b2c4e9c1cf513339824c3103f9eadc65e5d9b"
PACKED = "19bfe1d08389912f4551ad6009bad68b2727ed1b"
ARCHIVE = ROOT / "tests/reference/m3_accepted_rings" / PACKED[:10] / "openmpi.tar.xz"
SHA = "3d5a5cf4b2e026bebdb9a0916defddd4293cb4d58956d030c210c0d44d2e6fd5"


def trace(data, folder, rank, ticks, reference=None):
    log = {}
    for line in data[f"{folder}/{rank}.txt"].decode().splitlines():
        kind, owner, *row = line.split()
        require(int(owner) == rank, "misrouted history")
        log.setdefault(kind, []).append(row)
    history = log["TICK"]
    require(len(history) == ticks, "missing tick")
    for index, row in enumerate(history):
        require(len(row) == 18 and int(row[0]) == index + 1, "tick shape")
        require(all(math.isfinite(float(x)) for x in row[6:-1]), "nonfinite diagnostic")
        require(min(map(float, row[12:14])) > 0, "positivity")
        for x, bound in zip(row[14:17], (1e-12, 1e-10, 1e-9)):
            require(0 <= float(x) <= bound, "GCL, budget or projection")
        if reference:
            require(row[6:] == reference[index][6:], "serial state or diagnostic")
    digest = hashlib.sha256(data[folder + "/checkpoint"]).hexdigest()
    require(history[-1][-1] == digest, "last tick digest")
    return log


def storage(log, cells, faces):
    for key, setup, surface, ticks in (
        ("ADJACENCY", "FITSETUP", "OPFACES", list(range(1, 15))),
        ("OPENADJ", "OPENSETUP", "OPENFACES", [3, 7, 11]),
    ):
        require(len(ticks) == len(log[key]) == len(log[setup]) == len(log[surface]),
                "missing drift or reopening")
        for step, row, fit, view in zip(ticks, log[key], log[setup], log[surface]):
            tick, rows, links, slots, width, rebuilt = map(int, row)
            require(tick == step and 0 <= rows <= cells and 4*rows <= links <= 2*faces,
                    "incidence coverage")
            require(rebuilt == 0 and slots == links and width == 16, "side storage")
            require(fit[:6] == row and int(fit[6]) == 4*cells and int(fit[7]) == 2*faces,
                    "setup coverage or degree table")
            require(view[:3] == [str(tick), str(faces), "0"] and view[4] == "1",
                    "materialized surface catalogue")
            yield rows, links


def case(data, manifest, label, side):
    jobs = manifest[label]["jobs"]
    controls, prefix, resume = [f"{label}/{mode}{side}" for mode in ("serial", "prefix", "restart")]
    serial = trace(data, controls, 0, 16)["TICK"]
    require(data[controls + "/checkpoint"] == data[resume + "/checkpoint"], "resumed image")
    history = [[row[:-1] for row in serial]]
    for name, count, ticks, offset in ((prefix, 2, 2, 0), (resume, side, 14, 2)):
        placement = jobs[name.split("/")[1]]["nodes"]
        nodes = [node for node, cpu in placement if cpu]
        require(sorted(nodes) == ([0, 0] if not offset else [0]*(side//2) + [1]*(side//2)),
                "rank placement")
        logs = [trace(data, name, r, ticks, serial[offset:]) for r in range(count)]
        for t in range(ticks):
            for col in (1, 2):
                require(sum(int(log["TICK"][t][col]) for log in logs) == int(serial[offset+t][col]),
                        "cell inventory")
        history.extend([[row[:-1] for row in log["TICK"]] for log in logs])
    cells, faces = side**3, {4: 537, 8: 4061}[side]
    require(sum(int(log["RESUME"][0][1]) for log in logs) == int(serial[1][2])
            == {4: 32, 8: 128}[side], "pending cells")
    costs, pairs = [], []
    for log in logs:
        [restart], [parent], [cost] = log["RESTART"], log["PARENT"], log["COST"]
        require(restart[:2] == [str(side-1), "2"] and parent[:3] == ["1", str(cells), str(faces)],
                "last-rank reader or independent parent audit")
        require(0 < float(cost[0]) < math.inf and int(cost[1]) > 0, "timing or RSS")
        costs.append((float(cost[0]), int(cost[1]), int(cost[3])))
        pairs.extend(storage(log, cells, faces))
        history.append({k: log[k] for k in ("RESUME", "ADJACENCY", "OPENADJ", "FITSETUP",
                                            "OPENSETUP", "OPFACES", "OPENFACES")})
    history.append([c[2] for c in costs])
    seconds, rss, traffic = zip(*costs)
    return history, dict(max_seconds=max(seconds), peak_kib=max(rss), received=sum(traffic)), pairs


def verify(archive):
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == SHA, "archive checksum")
    with tarfile.open(archive, "r:xz") as bundle:
        data = {m.name: bundle.extractfile(m).read() for m in bundle}
    meta = json.loads(data["manifest.json"])
    require(meta["control"]["source"] == CONTROL and meta["packed"]["source"] == PACKED, "source")
    jobs = [job["job"] for build in meta.values() for job in build["jobs"].values()]
    require(len(jobs) == len(set(jobs)) == 13, "job coverage")
    require(len(meta["packed"]["jobs"]["fault4"]["nodes"]) == 4, "fault rank count")
    for r in range(4):
        lines = data[f"packed/fault4/{r}.txt"].decode().splitlines()
        require(len(lines) == 13 and all(line.split()[1] == str(r) for line in lines)
                and f"SLOPEFAULTS {r} finite missing close opening rollback retry" in lines
                and lines[1].startswith(f"STENCILFAULTS {r} gas potential limit rank flow retry ")
                and lines[1].endswith(" 20 537")
                and f"LLOYDFAULTS {r} checksum missing owner generation receipt witness rollback retry"
                in lines, "fault receipts")
    for side in (4, 8):
        old_history, old, baseline = case(data, meta, "control", side)
        history, new, pairs = case(data, meta, "packed", side)
        require(history == old_history and pairs == baseline, "changed work, traffic or physics")
        images = {mode: compare(data[f"control/{mode}{side}/checkpoint"],
                                data[f"packed/{mode}{side}/checkpoint"],
                                meta["control"]["binary"], meta["packed"]["binary"])
                  for mode in ("serial", "prefix", "restart")}
        rows, links = zip(*pairs)
        yield dict(side=side, control=old, packed=new, matching_bytes=images,
                   rows=[min(rows), max(rows)], max_sides=max(links),
                   index_bytes=[24*side**3, 16*max(rows)], degrees=4*side**3,
                   old_closure_bytes=32*side**3)


if __name__ == "__main__":
    print(json.dumps(list(verify(ARCHIVE)), allow_nan=False, indent=2))
