"""Replay both owner builds and separate ordinary storage from explicit collection."""
import hashlib
from importlib import import_module
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "benchmarks/m3"))
metrics = import_module("owner-metrics.verify")
rings, require = metrics.rings, metrics.require
SOURCE = "666822ebdea0b09b61eb111e313f2eea291b8f32"
ARCHIVE = ROOT / "tests/reference/m3_surface_export" / SOURCE[:10] / "openmpi.tar.xz"
SHA = "60a9b2f91ea890a05e8da3b895bc4965b9ee1bfb96a515b1e55709360ca66b24"


def allocations(before, after):
    for name in ("SURFACES", "POLYGONS", "TENSORS", "CLOSEGAS", "CLOSEFIELD",
                 "WRITERRATES", "CELLBLOCKS"):
        require(after[name] == before[name], "changed owner or geometry inventory")
    for name in ("FACECUT", "OPENFACECUT"):
        require(len(before[name]) == len(after[name]), "missing surface cut")
        for a, b in zip(before[name], after[name]):
            require(a[:7] == b[:7] and a[7:] == ["40", "80", "0"]
                    and b[7:] == ["0", "104", "0"], "wrong cut or unrequested export")
    for surface, cut in zip(after["SURFACES"], after["FACECUT"]):
        tick, n, cap, slot, tensors, fans, detail, header, polygons, arrays = map(int, surface)
        step, count, entry, full, traces, width, dropped, _, fixed, _ = map(int, cut)
        require(tick == step and n == count == full + traces + dropped
                and cap == tensors == full and dropped > 0, "missing or duplicated surface")
        shared = (slot*cap + tensors*detail + fans*header + polygons + arrays
                  + count*entry + traces*width)
        old, new = shared + dropped*40 + 80, shared + fixed
        require(old > new, "no reduction")
        yield dict(dropped=dropped, requested=[old, new], saved=old-new)


def exported(log, ranks, side):
    [row] = log["EXPORT"]
    cells, own, faces, cached, received = map(int, row[:5])
    seconds, peak = float(row[5]), int(row[6])
    tick, produced, _, total, _ = map(int, log["LLOYDFLUX"][-1])
    require(len(row) == 7 and len(log["LLOYDFLUX"]) == 4 and tick == (16 if ranks == 1 else 14)
            and faces == total == int(log["SURFACES"][-1][1]) and 0 <= produced <= faces
            and cached == (0 if ranks == 1 else faces), "stale or absent face collection")
    require(cells == side**3 and own == int(log["CLOSEGAS"][-1][2])
            and 0 < seconds < float("inf") and peak >= int(log["COST"][0][1]), "field or cost")
    # Each all-gather packet adds a 25-byte MPI layout envelope. The field
    # carries 16 header bytes, the surface block carries 48.
    field = 41*(ranks-1) + 24*(cells-own)
    surfaces = 73*(ranks-1) + 48*(faces-produced)
    require(received == field + surfaces, "unaccounted diagnostic traffic")
    return dict(own=own, produced=produced, field=field, surfaces=surfaces,
                received=received, seconds=seconds, peak_kib=peak)


def verify(archive):
    list(metrics.verify(metrics.ARCHIVE))
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == SHA, "archive checksum")
    old, baseline = metrics.read(metrics.ARCHIVE)
    new, candidate = metrics.read(archive)
    control, distributed = baseline["packed"], candidate["packed"]
    require(control["source"] == metrics.ROUTED and distributed["source"] == SOURCE, "source")
    a, b = candidate["widths"]
    require(a["source"] == metrics.ROUTED and b["source"] == SOURCE
            and a["job"][0] == b["job"][0] and [a["job"][1], b["job"][1]] == ["0", "1"]
            and a["sizes"] == b["sizes"] and len(b["sizes"]) == 3 and b["sizes"][2] == 32,
            "changed fixed headers or closure scratch")
    jobs = distributed["jobs"]
    require(jobs.keys() == control["jobs"].keys() and len({j["job"] for j in jobs.values()}) == 8,
            "job coverage")
    require(len(jobs["fault4"]["nodes"]) == 4 and len(jobs["whole4"]["nodes"]) == 1,
            "fault or full rank count")
    for rank in range(4):
        key = f"packed/fault4/{rank}.txt"
        require(old[key] == new[key], "changed rejection, rollback or retry")
    full = metrics.whole_rank(old, new)
    whole = rings.trace(new, "packed/whole4", 0, 16)
    yield dict(widths=b["sizes"], whole_requested=full["requested"][1], seconds=full["seconds"],
               peak_kib=full["peak_kib"], collection=exported(whole, 1, 4))
    for side in (4, 8):
        old_history, original, reference = rings.case(old, baseline, "packed", side)
        history, current, pairs = rings.case(new, candidate, "packed", side)
        require(history == old_history and pairs == reference, "changed work, traffic or physics")
        images = {mode: rings.compare(old[f"packed/{mode}{side}/checkpoint"],
                                      new[f"packed/{mode}{side}/checkpoint"],
                                      control["binary"], distributed["binary"])
                  for mode in ("serial", "prefix", "restart")}
        rows, costs = [], []
        for rank in range(side):
            before, after = [rings.trace(data, f"packed/restart{side}", rank, 14)
                             for data in (old, new)]
            metrics.charts.cells.cell_counts(after, side, False)
            rows.extend(allocations(before, after))
            costs.append(exported(after, side, side))
        require(sum(c["produced"] for c in costs) == {4: 537, 8: 4061}[side]
                and sum(c["own"] for c in costs) == side**3, "missing or repeated owner")
        for rank in (0, 1):
            prefix = rings.trace(new, f"packed/prefix{side}", rank, 2)
            metrics.charts.cells.cell_counts(prefix, side, True)
            require(not ({"FACECUT", "OPENFACECUT", "EXPORT"} & prefix.keys()),
                    "unexpected synchronized prefix")
        ranges = {k: [min(r[k] for r in rows), max(r[k] for r in rows)]
                  for k in ("dropped", "saved")}
        peak = list(map(max, zip(*(r["requested"] for r in rows))))
        diagnostic = {k: sum(c[k] for c in costs) for k in ("field", "surfaces", "received")}
        diagnostic.update({k: max(c[k] for c in costs) for k in ("seconds", "peak_kib")})
        yield dict(side=side, control=original, distributed=current, matching_bytes=images,
                   peak_requested=peak, observations=len(rows), collection=diagnostic, **ranges)


if __name__ == "__main__":
    print(json.dumps(list(verify(ARCHIVE)), allow_nan=False, indent=2))
