"""Replay compact publication, including staged and transient surface storage."""
import hashlib
from importlib import import_module
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "benchmarks/m3"))
prior = import_module("surface-export.verify")
metrics, rings, require = prior.metrics, prior.rings, prior.require
SOURCE = "86dea2a61bc0614e36d700c181d1363327c90a9e"
ARCHIVE = ROOT / "tests/reference/m3_owner_publication" / SOURCE[:10] / "openmpi.tar.xz"
SHA = "ef148225fabe31b4d3963af1cc6ed43c4005c62627cdbc5272259b956773b53c"


def widths(candidate):
    sizes = candidate["widths"]
    require(set(sizes) == {prior.SOURCE, SOURCE}, "probe sources")
    a, b = sizes[prior.SOURCE], sizes[SOURCE]
    require(len(a) == len(b) == 14 and a[2:] == b[2:]
            and b[2:7] == [176, 200, 56, 32, 1] and b[9:13] == [16384, 32768, 32768, 262144],
            "geometry or scratch layout")
    # Include one assembly and one nested instance in the profile.
    increase = [b[i]-a[i] for i in (0, 1)]
    require(increase == [b[4], b[4]], "unexplained report growth")
    return dict(assembly=[a[0], b[0]], profile=[a[1], b[1]], extra=sum(increase),
                closure=b[5], mask=b[6], digest=b[7], builder=b[8],
                seal=b[9:11], planes=b[11:13], cow=b[13])


def compare_packets(candidate, after, name, rank):
    source = candidate["control_packets"][name][str(rank)]
    require(source == [["PAIRING", str(rank), *r] for r in after["PAIRING"]],
            "changed or missing moment publication")


def allocations(before, after, side, layout, whole=False):
    for name in ("SURFACES", "POLYGONS", "TENSORS", "CLOSEGAS", "CLOSEFIELD", "LLOYDFLUX",
                 "WRITERRATES", "CELLBLOCKS", "FACECUT", "OPENFACECUT"):
        require(after[name] == before[name], "changed owner or geometry inventory")
    steps = [4, 8, 12, 16] if whole else metrics.charts.STEPS
    for name in ("SURFACES", "FACECUT", "PUBLICATION"):
        require([int(r[0]) for r in after[name]] == steps, "missing or stale publication")
    for surface, cut, stage in zip(after["SURFACES"], after["FACECUT"], after["PUBLICATION"]):
        tick, n, cap, slot, tensors, fans, detail, header, polygons, arrays = map(int, surface)
        _, count, entry, full, traces, width, dropped, remote, fixed, cached = map(int, cut)
        _, patch, dense, entries, staged, builder, assigned = map(int, stage)
        _, incident, total, _ = map(int, after["POLYGONS"][tick-1])
        _, kept, _, imported, _ = map(int, after["TENSORS"][tick-1])
        require(n == total == entries == full+traces+dropped and patch == incident
                and staged == n-incident and dense == cached == 0
                and assigned == kept == cap == tensors == full == incident+imported
                and builder == layout["builder"], "publication capacity or assignment")
        require(slot == 200 and entry == 16 and width == 64 and
                ((count, fixed, remote, full) == (0, 8, 40, n) if whole else
                 (count, fixed, remote) == (n, 104, 0) and dropped > 0),
                "unexpected dense fallback or projection")
        reference = list(map(int, after["PAIRING"][tick-1]))
        require(reference[0] == tick and reference[2] == incident
                and len(reference) == 12 and min(reference) >= 0, "missing tile")
        # These fixtures fit one 512-cell tile. Every decoded packet
        # and the seven-word reconstructed plane buffer coexist.
        packet = sum(reference[7:9])
        planes = layout["planes"][int(side == 8)]
        require(0 < packet and n*56 <= planes, "tile accounting")
        # Every incident heap payload moves with its face. Imported
        # covariances are allocated only after the receipt vote.
        local = polygons + arrays + fans*header + incident*detail
        heap = local + imported*detail
        initial = [local+(patch+n)*slot, local+patch*slot+entries*entry+staged*width+builder]
        assigned_old = n*slot + heap + 8
        assigned_new = assigned*slot + heap + entries*entry + staged*width + 104
        accepted = cap*slot + heap + count*entry + traces*width + fixed
        require(staged-traces == imported+dropped, "unreleased transport slots")
        # Compare live capacities and then bound a move instead of in-place
        # realloc. Include decoded tile packets and replay scratch, but
        # exclude transport copies, support tables and cells.
        mask = side**3 * layout["mask"]
        closure = side**3 * layout["closure"]
        seal = layout["seal"]
        common = 0 if whole else max(closure, layout["digest"]+seal[1])
        moving = 0 if whole else max(closure, layout["digest"]+sum(seal))
        # Control grows its transport Vec from zero while the dense
        # catalogue is live. It shrinks the two allocations successively.
        old_traces = 0 if not traces else 1 << (max(traces, 4)-1).bit_length()
        old_pack = assigned_old + mask + count*entry + old_traces*width
        decoded = [size+planes+packet for size in initial]
        old_peak = max(decoded[0], assigned_old+mask+common, old_pack)
        old_move = max(old_peak, decoded[0]+planes//2, assigned_old+mask+moving)
        if not whole:
            old_move = max(old_move, old_pack+full*slot, old_pack+old_traces*width//2,
                           accepted+mask+old_traces*width)
        # New path expands the patch before any new tensor allocation.
        # Shrinking the projected array follows closure and seal release.
        expand = assigned_new + patch*slot - imported*detail if imported else 0
        new_peak = max(decoded[1], assigned_new+mask+common+layout["cow"]) + layout["extra"]
        new_move = max(decoded[1]+planes//2, expand,
                       assigned_new+mask+max(moving+layout["cow"], traces*width)) + layout["extra"]
        require(initial[1] < initial[0] and new_peak < old_peak, "no publication reduction")
        yield dict(faces=n, patch=patch, imported=imported, staged=staged, released=staged-traces,
                   accepted=accepted, packet=packet, publication=initial, assignment=[assigned_old, assigned_new],
                   live=[old_peak, new_peak], overlap=[old_move, new_move],
                   saved=old_peak-new_peak, under_control=old_peak-new_move)


def summary(rows):
    ranges = {k: [min(r[k] for r in rows), max(r[k] for r in rows)]
              for k in ("patch", "imported", "staged", "released", "packet", "saved", "under_control")}
    peak = {k: list(map(max, zip(*(r[k] for r in rows))))
            for k in ("publication", "assignment", "live", "overlap")}
    return dict(observations=len(rows), faces=rows[0]["faces"],
                accepted=max(r["accepted"] for r in rows), **ranges, **peak)


def verify(archive):
    list(prior.verify(prior.ARCHIVE))
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == SHA, "archive checksum")
    old, baseline = metrics.read(prior.ARCHIVE)
    new, candidate = metrics.read(archive)
    control, compact = baseline["packed"], candidate["packed"]
    require(control["source"] == prior.SOURCE and compact["source"] == SOURCE, "source")
    layout = widths(candidate)
    jobs = compact["jobs"]
    require(jobs.keys() == control["jobs"].keys() and len({j["job"] for j in jobs.values()}) == 8,
            "job coverage")
    require(len(jobs["fault4"]["nodes"]) == 4 and len(jobs["whole4"]["nodes"]) == 1,
            "fault or full rank count")
    for rank in range(4):
        key = f"packed/fault4/{rank}.txt"
        require(old[key] == new[key], "changed rejection, rollback or retry")
    full = metrics.whole_rank(old, new)
    before, after = [rings.trace(data, "packed/whole4", 0, 16) for data in (old, new)]
    compare_packets(candidate, after, "whole4", 0)
    yield dict(layout=layout, whole=summary(list(allocations(before, after, 4, layout, True))),
               seconds=full["seconds"], peak_kib=full["peak_kib"], collection=prior.exported(after, 1, 4))
    for side in (4, 8):
        old_history, original, reference = rings.case(old, baseline, "packed", side)
        history, current, pairs = rings.case(new, candidate, "packed", side)
        require(history == old_history and pairs == reference, "changed work, traffic or physics")
        images = {mode: rings.compare(old[f"packed/{mode}{side}/checkpoint"],
                                      new[f"packed/{mode}{side}/checkpoint"],
                                      control["binary"], compact["binary"])
                  for mode in ("serial", "prefix", "restart")}
        rows, costs = [], []
        for rank in range(side):
            before, after = [rings.trace(data, f"packed/restart{side}", rank, 14)
                             for data in (old, new)]
            metrics.charts.cells.cell_counts(after, side, False)
            compare_packets(candidate, after, f"restart{side}", rank)
            rows.extend(allocations(before, after, side, layout))
            costs.append(prior.exported(after, side, side))
        require(sum(c["produced"] for c in costs) == {4: 537, 8: 4061}[side]
                and sum(c["own"] for c in costs) == side**3, "missing or repeated owner")
        for rank in (0, 1):
            prefix = rings.trace(new, f"packed/prefix{side}", rank, 2)
            metrics.charts.cells.cell_counts(prefix, side, True)
            require(not ({"PUBLICATION", "FACECUT", "OPENFACECUT", "EXPORT"} & prefix.keys()),
                    "unexpected synchronized prefix")
        diagnostic = {k: sum(c[k] for c in costs) for k in ("field", "surfaces", "received")}
        diagnostic.update({k: max(c[k] for c in costs) for k in ("seconds", "peak_kib")})
        yield dict(side=side, control=original, compact=current, matching_bytes=images,
                   collection=diagnostic, **summary(rows))


if __name__ == "__main__":
    print(json.dumps(list(verify(ARCHIVE)), allow_nan=False, indent=2))
