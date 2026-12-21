"""Replay both owner publication paths and compare allocated capacities."""
import hashlib
from importlib import import_module
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "benchmarks/m3"))
prior = import_module("owner-publication.verify")
metrics, rings, require = prior.metrics, prior.rings, prior.require
SOURCE = "f477a908d442a6db101230ccd45fe5a1360223f9"
ARCHIVE = ROOT / "tests/reference/m3_owner_demand" / SOURCE[:10] / "openmpi.tar.xz"
SHA = "a7c0c32095eb573f470bc347b15201e78586b22bf858d6e961cb8077faaa98ef"


def widths(baseline, candidate):
    old = prior.widths(baseline)
    sizes = candidate["widths"]
    require(set(sizes) == {prior.SOURCE, SOURCE}, "probe sources")
    a, b = sizes[prior.SOURCE], sizes[SOURCE]
    require(len(a) == len(b) == 14 and a[2:] == b[2:]
            and b[2:9] == [176, 200, 64, 24, 32, 24, 8]
            and b[9] == old["digest"] and b[10] == 8
            and a[:2] == [old["assembly"][1], old["profile"][1]], "layout or scratch width")
    growth = [b[i]-a[i] for i in range(2)]
    require(growth == [b[4], b[4]], "unexplained report growth")
    return dict(assembly=[a[0], b[0]], profile=[a[1], b[1]], extra=sum(growth),
                field=b[4], readers=b[5:7], vector=b[7], word=b[8], digest=b[9],
                headers=dict(zip((1, 4, 8), b[11:])), closure=old["closure"], mask=old["mask"],
                builder=[old["builder"], old["builder"]+2*b[10]], seal=old["seal"],
                planes=old["planes"], cow=old["cow"])


def allocations(before, after, side, layout, whole=False):
    for name in ("SURFACES", "POLYGONS", "TENSORS", "CLOSEGAS", "CLOSEFIELD", "LLOYDFLUX",
                 "WRITERRATES", "CELLBLOCKS", "FACECUT", "OPENFACECUT", "PAIRING"):
        require(after[name] == before[name], "changed owner or geometry inventory")
    steps = [4, 8, 12, 16] if whole else metrics.charts.STEPS
    pending = after.get("DEFERRED", [])
    require([int(r[0]) for r in pending] == ([] if whole else steps), "missing deferred receipt")
    require([int(r[0]) for r in after["PUBLICATION"]] == steps, "missing or stale publication")
    ranks = 1 if whole else side
    cells = side**3
    for i, step in enumerate(steps):
        _, n, cap, slot, tensors, fans, detail, header, polygons, arrays = map(int, after["SURFACES"][i])
        _, count, entry, full, traces, width, dropped, _, fixed, cached = map(int, after["FACECUT"][i])
        _, patch, dense, entries, staged, builder, assigned = map(int, after["PUBLICATION"][i])
        _, incident, total, _ = map(int, after["POLYGONS"][step-1])
        _, kept, _, imported, _ = map(int, after["TENSORS"][step-1])
        previous = list(map(int, before["PUBLICATION"][i]))
        require(previous == [step, patch, 0, entries, n-incident, layout["builder"][0], assigned]
                and builder == layout["builder"][1] and dense == staged == cached == 0
                and n == total == entries == full+traces+dropped and patch == incident
                and assigned == kept == cap == tensors == full == incident+imported
                and (slot, entry, width) == (200, 16, 64), "capacity or ownership mismatch")
        own, remote = map(int, after["PAIRING"][step-1][7:9])
        all_bodies = own + remote
        headers = layout["headers"][ranks]
        slots = cells*layout["word"]
        digest = layout["digest"]
        tile = 2*layout["vector"]+32
        if whole:
            require(incident == n and count == remote == 0, "unexpected full-rank staging")
        else:
            require(list(map(int, pending[i])) == [
                step, all_bodies, remote, headers, slots, tile, digest, layout["field"]
            ], "retained packet storage")
        local = polygons + arrays + fans*header + incident*detail
        heap = local + imported*detail
        accepted = cap*slot + heap + count*entry + traces*width + fixed
        removed = (n-incident)*width
        # Both decoders own the same complete tile. Only the new single-tile
        # path opens a second ordered seal alongside the plane receipt.
        planes = layout["planes"][int(side == 8)]
        seal = layout["seal"]
        common = local + patch*slot + entries*entry + all_bodies + headers + slots + planes
        decode = [common + layout["builder"][k] + ranks*layout["readers"][k] for k in (0, 1)]
        decode[0] += removed
        decode[1] += 0 if whole else digest+seal[1]
        # At tensor delivery the local producer's block has been released.
        # The temporary import projections coexist with the enlarged patch.
        retained = 0 if whole else remote + headers + slots + tile
        base = assigned*slot + heap + entries*entry + 104
        assignment = [base+removed, base+retained]
        imports = imported*width + layout["vector"]
        # The eager route frees closure sums before the seal. Deferred
        # replay binds exactly the row consumed by closure and retains the
        # selected transports while the old sealed bodies are still live.
        mask = cells*layout["mask"]
        closure = cells*layout["closure"]
        hashing = digest+seal[1]+layout["cow"]
        eager = 0 if whole else max(closure+layout["cow"], hashing)
        replay = 0 if whole else closure+hashing+traces*width
        route = [assignment[0]+mask+eager, assignment[1]+mask+replay]
        live = [max(decode[0], assignment[0], route[0]),
                max(decode[1], assignment[1]+imports, route[1])]
        # Charge a moving realloc for the old plane buffer, the growing
        # patch (before new tensor heaps), seal flush, or transport shrink.
        # Neither path grows two vectors simultaneously.
        overlap = [max(live[k], decode[k]+planes//2,
                       assignment[k]+(imports if k else 0)+patch*slot-imported*detail if imported else 0,
                       route[k]+(0 if whole else seal[0])) for k in (0, 1)]
        overlap[0] = max(overlap[0], assignment[0]+mask+traces*width)
        for row in (decode, assignment, route, live, overlap):
            row[1] += layout["extra"]
        yield dict(faces=n, patch=patch, imported=imported, projections=n-incident, removed=removed,
                   accepted=accepted, bodies=all_bodies, retained=retained, transports=traces,
                   decode=decode, assignment=assignment, route=route, live=live, overlap=overlap,
                   saved=live[0]-live[1], under_control=live[0]-overlap[1])


def summary(rows):
    ranges = {k: [min(r[k] for r in rows), max(r[k] for r in rows)]
              for k in ("patch", "imported", "projections", "removed", "bodies", "retained",
                        "transports", "saved", "under_control")}
    peak = {k: list(map(max, zip(*(r[k] for r in rows))))
            for k in ("decode", "assignment", "route", "live", "overlap")}
    return dict(observations=len(rows), faces=rows[0]["faces"],
                accepted=max(r["accepted"] for r in rows), **ranges, **peak)


def verify(archive):
    list(prior.verify(prior.ARCHIVE))
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == SHA, "archive checksum")
    old, baseline = metrics.read(prior.ARCHIVE)
    new, candidate = metrics.read(archive)
    control, deferred = baseline["packed"], candidate["packed"]
    require(control["source"] == prior.SOURCE and deferred["source"] == SOURCE, "source")
    layout = widths(baseline, candidate)
    jobs = deferred["jobs"]
    require(jobs.keys() == control["jobs"].keys() and len({j["job"] for j in jobs.values()}) == 8,
            "job coverage")
    require(len(jobs["fault4"]["nodes"]) == 4 and len(jobs["whole4"]["nodes"]) == 1,
            "fault or full rank count")
    for rank in range(4):
        key = f"packed/fault4/{rank}.txt"
        require(old[key] == new[key], "changed rejection, rollback or retry")
    full = metrics.whole_rank(old, new)
    before, after = [rings.trace(data, "packed/whole4", 0, 16) for data in (old, new)]
    yield dict(layout=layout, whole=summary(list(allocations(before, after, 4, layout, True))),
               seconds=full["seconds"], peak_kib=full["peak_kib"],
               collection=prior.prior.exported(after, 1, 4))
    for side in (4, 8):
        old_history, original, reference = rings.case(old, baseline, "packed", side)
        history, current, pairs = rings.case(new, candidate, "packed", side)
        require(history == old_history and pairs == reference, "changed work, traffic or physics")
        images = {mode: rings.compare(old[f"packed/{mode}{side}/checkpoint"],
                                      new[f"packed/{mode}{side}/checkpoint"],
                                      control["binary"], deferred["binary"])
                  for mode in ("serial", "prefix", "restart")}
        rows, costs = [], []
        for rank in range(side):
            before, after = [rings.trace(data, f"packed/restart{side}", rank, 14)
                             for data in (old, new)]
            metrics.charts.cells.cell_counts(after, side, False)
            rows.extend(allocations(before, after, side, layout))
            costs.append(prior.prior.exported(after, side, side))
        require(sum(c["produced"] for c in costs) == {4: 537, 8: 4061}[side]
                and sum(c["own"] for c in costs) == side**3, "missing or repeated owner")
        for rank in (0, 1):
            prefix = rings.trace(new, f"packed/prefix{side}", rank, 2)
            metrics.charts.cells.cell_counts(prefix, side, True)
            require(not ({"PUBLICATION", "DEFERRED", "FACECUT", "OPENFACECUT", "EXPORT"} & prefix.keys()),
                    "unexpected synchronized prefix")
        diagnostic = {k: sum(c[k] for c in costs) for k in ("field", "surfaces", "received")}
        diagnostic.update({k: max(c[k] for c in costs) for k in ("seconds", "peak_kib")})
        yield dict(side=side, control=original, deferred=current, matching_bytes=images,
                   collection=diagnostic, **summary(rows))


if __name__ == "__main__":
    print(json.dumps(list(verify(ARCHIVE)), allow_nan=False, indent=2))
