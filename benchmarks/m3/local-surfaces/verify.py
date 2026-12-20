"""Replay rank-local exact chart storage, checkpoint and geometry controls."""
import hashlib
from importlib import import_module
import json
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "benchmarks/m3"))
cells = import_module("operator-cells.verify")
rings, require = cells.rings, cells.require
CONTROL = "9cb612d93a101151970c7f4b635b71eaca64ec6e"
LOCAL = "bde6af0fc0e1fb999ca243615393213ef412bfe1"
ARCHIVE = ROOT / "tests/reference/m3_local_surfaces" / LOCAL[:10] / "openmpi.tar.xz"
SHA = "917176fff45851d692e6446acbc1876b4f4a414264b6ce7411b266bf9f9a3662"
STEPS = [2, 6, 10, 14]


def storage(before, after):
    n, cap, _, tensors, fans, _, _, polygons, arrays = before
    require(cap >= n >= tensors >= fans > 0, "retained chart counts")
    require(polygons >= 72*fans and polygons % 24 == 0 and arrays >= 80*fans
            and (arrays + 16*fans) % 32 == 0, "invalid polygon or chart arrays")
    sizes = []
    for row, widths in zip((before, after), ((256, 72, 0), (200, 80, 56))):
        slot, detail, header = widths
        require(row == [n, cap, slot, tensors, fans, detail, header, polygons, arrays],
                "changed chart, tensor or allocation")
        heap = tensors*detail + fans*header + polygons + arrays
        sizes.append(cap*slot + heap)
    extra = tensors*8 + fans*56
    require(sizes[0] - sizes[1] == cap*56 - extra, "net allocation")
    return dict(faces=n, capacity=cap, tensors=tensors, charts=fans, requested=sizes,
                extra_heap=extra, saved=sizes[0] - sizes[1], occupied_saved=n*56 - extra)


def census(before, after, rank, side):
    n, peers = side**3, side - 1
    faces = {4: 537, 8: 4061}[side]
    for key in ("POLYGONS", "TENSORS", "CLOSEGAS", "CLOSEFIELD", "WRITERRATES", "CELLBLOCKS"):
        require(before[key] == after[key], "changed owner or geometry inventory")
        expected = list(range(1, 15)) if key in ("TENSORS", "POLYGONS") else STEPS
        require([int(r[0]) for r in after[key]] == expected, "missing or stale inventory")
    for log in (before, after):
        require([int(r[0]) for r in log["SURFACES"]] == STEPS, "missing or stale surface")
    for i, t in enumerate(STEPS):
        row = storage(*[list(map(int, log["SURFACES"][i][1:])) for log in (before, after)])
        _, resident, total, _ = map(int, after["POLYGONS"][t-1])
        _, tensors, _, imported, _ = map(int, after["TENSORS"][t-1])
        require(row["faces"] == total == faces and tensors == row["tensors"] == resident + imported
                and row["charts"] <= resident and int(after["SURFACES"][i][8]) >= resident*72,
                "incident polygon or flux ownership")
        _, count, own, gas, review, union, kept = map(int, after["CLOSEGAS"][i])
        require(count == n and own == kept and own <= gas <= union <= n and review == n // side,
                "closing coverage")
        require(list(map(int, after["CLOSEFIELD"][i])) == [t, n, own, union, own, own]
                and list(map(int, after["WRITERRATES"][i])) == [t, own, own, n, 0, 200*peers],
                "field or rate storage")
        _, rounds, peak, packed, remote = map(int, after["CELLBLOCKS"][i])
        require(rounds == n // 32 and 0 <= peak <= 32 and (peak <= own if rank else peak == 32)
                and packed == 88*peak + 128*(1 if rank else side)
                and remote == (0 if rank else 128*peers*rounds + 88*(n-own)), "cell intervals")
        yield own, row


def whole(data, meta):
    logs, costs = [], []
    for label in ("control", "packed"):
        require(len(meta[label]["jobs"]["whole4"]["nodes"]) == 1, "full rank count")
        base = f"{label}/serial4"
        name = f"{label}/whole4"
        require(data[name+"/checkpoint"] == data[base+"/checkpoint"], "full rank checkpoint")
        serial = rings.trace(data, base, 0, 16)["TICK"]
        log = rings.trace(data, name, 0, 16, serial)
        require([int(r[0]) for r in log["SURFACES"]] == [4, 8, 12, 16], "full rank steps")
        require(all(list(map(int, row)) == [t, 537, 537, 0]
                    for t, row in enumerate(log["POLYGONS"], 1))
                and len(log["POLYGONS"]) == len(log["TENSORS"]) == 16
                and all(list(map(int, row)) == [t, 537, 0, 0, 0]
                        for t, row in enumerate(log["TENSORS"], 1)), "full rank holdings")
        [(seconds, peak, _, received)] = log["COST"]
        require(int(received) == 0 and 0 < float(seconds) < float("inf") and int(peak) > 0,
                "full rank cost")
        costs.append(dict(seconds=float(seconds), peak_kib=int(peak)))
        logs.append(log)
    items = [storage(*[list(map(int, log["SURFACES"][i][1:])) for log in logs])
             for i in range(4)]
    require(all(row == items[0] and row["tensors"] == row["faces"] == 537 for row in items),
            "incomplete full rank")
    return dict(control=costs[0], local=costs[1], **items[0])


def verify(archive):
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == SHA, "archive checksum")
    with tarfile.open(archive, "r:xz") as bundle:
        data = {m.name: bundle.extractfile(m).read() for m in bundle}
    meta = json.loads(data["manifest.json"])
    control, local = meta["control"], meta["packed"]
    require(control["source"] == CONTROL and local["source"] == LOCAL, "source")
    for run, slot in ((control, 256), (local, 200)):
        require(run["widths"] == [slot, 152, 64, 64, 80, 48, 24, 72], "unexpected type sizes")
    jobs = [job["job"] for build in meta.values() for job in build["jobs"].values()]
    require(len(jobs) == len(set(jobs)) == 15, "job coverage")
    require(len(local["jobs"]["fault4"]["nodes"]) == 4, "fault rank count")
    for rank in range(4):
        lines = data[f"packed/fault4/{rank}.txt"].decode().splitlines()
        require(len(lines) == 14 and all(line.split()[1] == str(rank) for line in lines)
                and f"TENSORFAULTS {rank} finite missing rollback retry common flux" in lines
                and f"SIDEFAULTS {rank} surface rollback retry" in lines
                and f"CELLFAULTS {rank} late-field rollback retry" in lines
                and f"SLOPEFAULTS {rank} finite missing close opening rollback retry" in lines
                and f"LLOYDFAULTS {rank} checksum missing owner generation receipt witness rollback retry"
                in lines, "rollback receipts")
    dense = storage(control["dense"], local["dense"])
    total, collapsed, area, closure = local["closure"]
    require(local["closure"] == control["closure"] and int(collapsed) > 0
            and int(total) == dense["faces"] == dense["tensors"]
            and 0 <= float(area) <= 128*sys.float_info.epsilon and 0 <= float(closure) <= 1e-10,
            "dense shear fallback or area closure")
    yield dict(dense_shear=dense, whole_rank=whole(data, meta))
    for side in (4, 8):
        old_history, old, baseline = rings.case(data, meta, "control", side)
        history, new, pairs = rings.case(data, meta, "packed", side)
        require(history == old_history and pairs == baseline, "changed work, traffic or physics")
        images = {mode: rings.compare(data[f"control/{mode}{side}/checkpoint"],
                                      data[f"packed/{mode}{side}/checkpoint"],
                                      control["binary"], local["binary"])
                  for mode in ("serial", "prefix", "restart")}
        cuts = []
        for rank in range(side):
            logs = [rings.trace(data, f"{label}/restart{side}", rank, 14)
                    for label in ("control", "packed")]
            for log in logs:
                cells.cell_counts(log, side, False)
            cuts.append(list(census(*logs, rank, side)))
        for close in zip(*cuts):
            require(sum(own for own, _ in close) == side**3, "missing owner")
        rows = [row for cut in cuts for _, row in cut]
        fields = {k: [min(r[k] for r in rows), max(r[k] for r in rows)]
                  for k in ("capacity", "tensors", "charts", "extra_heap", "saved")}
        require(fields["saved"][0] > 0, "no reduction on a sparse rank")
        peak = list(map(max, zip(*(r["requested"] for r in rows))))
        yield dict(side=side, control=old, local=new, matching_bytes=images,
                   peak_requested=peak, observations=len(rows),
                   global_face_slots=local["widths"][0]*rows[0]["capacity"],
                   global_cell_slots=local["widths"][1]*side**3, **fields)


if __name__ == "__main__":
    print(json.dumps(list(verify(ARCHIVE)), allow_nan=False, indent=2))
