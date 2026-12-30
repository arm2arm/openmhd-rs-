"""Read the four sealed 500 Myr stellar-winds endpoints. No solver or mock data."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
WINDS = HERE.parents[2] / "galaxy/stellar-winds"
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(WINDS))
import summary
from observers import apertures, check, digest, require
from parent_halo import Catalogue, Particle

KINDS = ("dark", "disc", "bulge", "young", "holes")
GIGAYEARS = 3.085677581491367e16 / 31557600e9
# Coordinates relative to the bulge, embedded without periodic contacts.
OFFSET = 1024.
SIDE = 2 * OFFSET


def cases():
    for scale, count in (("original", 1), ("fivefold", 5)):
        source = WINDS if count == 1 else WINDS / "fivefold"
        record = json.loads((source / "evidence.json").read_bytes())
        for mode, proof in record["cases"].items():
            yield scale + "-" + mode, count, source, record, mode, proof


def verify(folder, source, record, mode, proof):
    rows = summary.verify(source / proof["frame_index"], source)
    require(proof["exit"] == 0, "archive exit")
    if "rows_sha256" in proof:
        require(digest(source / proof["frame_index"]) == proof["rows_sha256"], "changed index")
    paths = {"receipt": proof["receipt_sha256"], "hashes": proof["manifest_sha256"],
             "history.tsv": proof["history_sha256"], "frames/frame-0100.bin": rows[-1]["sha256"],
             "frames/restart.bin": proof["restart_sha256"]}
    for path, expected in paths.items():
        require(digest(folder / path) == expected, f"wrong {path}")
    receipt = (folder / "receipt").read_text().splitlines()
    require(record["workflow_driver_sha256"] + "  solver" in receipt and receipt[-1] == "status 0",
            "workflow receipt")
    return rows, dict(workflow=proof["workflow"], archive=record["archive_sha256"],
                      source=record["source"], executable=record["executable_sha256"],
                      driver=record["workflow_driver_sha256"], files=paths,
                      index=digest(source / proof["frame_index"]), mode=mode)


def unpack(file, kinetic):
    raw = file.read_bytes()
    require(raw[:8] == (b"galaxy07" if kinetic else b"galaxy06") and
            hashlib.sha256(raw[:-32]).digest() == raw[-32:], "checkpoint version or checksum")
    x = np.frombuffer(raw, "<f8")[:-4]
    u = x.view("<u8")
    n = int(u[41])
    j = 42 + 13*n
    gas = x[42:j].reshape(n, 13)
    end = j + 1 + 11*int(u[j])
    b = x[j+1:end].reshape(-1, 11)
    require(np.all(x[17:20] == 500) and u[20] == 0 and math.isclose(x[11]*GIGAYEARS, .5),
            "expected isolated 500 kpc box at 500 Myr")
    require(np.isfinite(gas[:, 1:]).all() and np.isfinite(b[:, 2:]).all() and
            (gas[:, 4] > 0).all() and (b[:, 2] > 0).all(), "invalid inventory")
    require(len(x) == end + (13+n if kinetic else 0), "unexpected extension")
    if kinetic:
        require(x[end] == .25 and x[end+1] == 2 and int(u[end+12]) == n, "wind settings")
    return gas, b, x, u


def id_digest(ids):
    return hashlib.sha256(np.sort(ids).astype("<u8").tobytes()).hexdigest()


def census(gas, bodies, x, u, rows, factor):
    ids, kinds = bodies[:, :2].view("<u8").T
    require((kinds <= 4).all(), "unknown kind")
    body = {k: bodies[kinds == j] for j, k in enumerate(KINDS)}
    counts = [len(body[k]) for k in KINDS]
    require(counts[:3] == [factor*n for n in (150000, 80000, 25000)] and counts[4] == 0,
            "wrong initial population or unexpected hole")
    require(np.array_equal(np.sort(ids[kinds < 3]), np.arange(sum(counts[:3]), dtype="<u8")),
            "missing initial collisionless IDs")
    born = body["young"][:, 4]
    require(np.all((born >= 0) & (born <= x[11])), "birth outside run")
    all_ids = np.concatenate((ids, gas[:, 0].view("<u8")))
    next_name, split, merged = map(int, u[[23, 30, 31]])
    require(len(np.unique(all_ids)) == len(all_ids) and int(all_ids.max()) < next_name,
            "duplicate or out-of-range name")
    require(next_name - len(all_ids) == merged and len(gas) == rows[0]["cells"] + split - merged,
            "unexplained ID gaps")
    require((ids[kinds == 3] >= sum(counts[:3]) + int(rows[0]["cells"])).all(), "reused ID")
    row = rows[-1]
    require(row["cells"] == len(gas) and int(u[22]) == row["steps"], "wrong endpoint")
    components = {k: dict(count=len(v), mass=math.fsum(v[:, 2]), ids=id_digest(v[:, 0].view("<u8")))
                  for k, v in body.items()}
    components["gas"] = dict(count=len(gas), mass=math.fsum(gas[:, 4]),
                             ids=id_digest(gas[:, 0].view("<u8")))
    total = math.fsum(r["mass"] for r in components.values())
    check(total, row["mass"], "native mass")
    check(x[27], components["young"]["mass"], "young particles")
    check(x[27]*1e10, row["drawn_msun"], "drawn")
    check(x[26]*1e10, row["expected_msun"], "expected")
    return body, dict(components=components, mass=total, all_ids=len(all_ids), next_name=next_name,
                      initial_cells=int(rows[0]["cells"]), split=split, merged=merged,
                      unaccounted_names=next_name-len(all_ids)-merged,
                      relative_history_difference=total/row["mass"]-1, steps=int(u[22]),
                      softening=x[2], launched_event_mass=row["launched_msun"]/1e10,
                      expected_locked=x[26], drawn=x[27])


def align(frame, gas, bodies, body, time):
    raw = frame.read_bytes()
    magic, n, m, epoch = struct.unpack_from("<8sQQd", raw)
    require(magic == b"MWflow01" and n == len(gas) and epoch == time, "frame epoch")
    data = np.frombuffer(raw, "<f4", offset=32)
    cells = data[:10*n].reshape(n, 10)
    stars = data[10*n:].reshape(m, 5)
    require(np.isfinite(data).all(), "nonfinite frame")
    thermal = (gas[:, 5] - .5*np.sum(gas[:, 6:9]**2, axis=1)/gas[:, 4])/gas[:, 4]
    require(np.array_equal(cells[:, 6], (gas[:, 4]*1e10).astype("<f4"))
            and np.allclose(cells[:, 9], thermal, rtol=2e-6, atol=1e-5), "frame gas order")
    bulge = body["bulge"]
    centre = np.average(bulge[:, 5:8], axis=0, weights=bulge[:, 2])
    kinds = bodies[:, 1].view("<u8")
    take = (kinds == 1) | (kinds == 3)
    sample = bodies[take]
    ages = np.where(kinds[take] == 3, sample[:, 4]*GIGAYEARS, -1.)
    require(np.array_equal(stars[:, 3], (sample[:, 2]*1e10).astype("<f4"))
            and np.array_equal(stars[:, 4], ages.astype("<f4"))
            and np.allclose(stars[:, :3], sample[:, 5:8]-centre, rtol=2e-6, atol=1e-5),
            "stellar frame registration")
    return centre, cells[:, :3]


def fof(dark, positions):
    length = 100 / len(dark)**(1/3)
    pairs = cKDTree(positions).query_pairs(length, output_type="ndarray")
    graph = coo_matrix((np.ones(len(pairs), dtype=np.int8), pairs.T), shape=(len(dark),)*2)
    groups, labels = connected_components(graph, directed=False)
    sizes = np.bincount(labels)
    members = np.flatnonzero(sizes[labels] >= 64)
    stats = dict(link_kpc=length, total_groups=int(groups), linked_pairs=len(pairs),
                 kept_members=len(members), largest_count=int(sizes.max()))
    if not len(members):
        return [], stats
    ids = dark[:, 0].view("<u8")
    particles = (Particle(int(ids[i]), float(dark[i, 2]), tuple((positions[i]+OFFSET).tolist()),
                          int(labels[i]), "uniform") for i in members)
    catalogue = Catalogue(particles, SIDE, 64)
    halos = catalogue.catalogue()
    for halo in halos:
        halo["ids"] = id_digest(np.asarray(catalogue.members[halo["leader"]], dtype="<u8"))
        require(not halo["wide"], "periodic image ambiguity")
    return halos, stats


def component(mask, masses):
    return dict(count=int(np.count_nonzero(mask)), mass=float(np.sum(masses[mask])))


def reduce_case(folder, count, source, record, mode, proof):
    rows, evidence = verify(folder, source, record, mode, proof)
    gas, bodies, x, u = unpack(folder / "frames/restart.bin", mode == "kinetic")
    body, result = census(gas, bodies, x, u, rows, count)
    centre, rounded = align(folder / "frames/frame-0100.bin", gas, bodies, body, x[11]*GIGAYEARS)
    pos = {k: v[:, 5:8]-centre for k, v in body.items()}
    pos["gas"] = rounded.astype(float)
    require(all((np.abs(v) < OFFSET/2).all() for v in pos.values()), "translation too small")
    mass = {k: v[:, 2] for k, v in body.items()}
    mass["gas"] = gas[:, 4]
    names = {k: v[:, 0].view("<u8") for k, v in body.items()}
    names["gas"] = gas[:, 0].view("<u8")
    # Full spacing per coordinate plus a margin for the frame's centre accumulation.
    fuzz = np.linalg.norm(np.spacing(rounded).astype(float), axis=1) + 1e-7
    spheres = {}
    for r in (2, 10, 30):
        row = {k: component(np.linalg.norm(v, axis=1) <= r, mass[k]) for k, v in pos.items()}
        row["uncertain_gas"] = component(abs(np.linalg.norm(pos["gas"], axis=1)-r) <= fuzz, mass["gas"])
        spheres[str(r)] = row
    halos, stats = fof(body["dark"], pos["dark"])
    particles = {"stars": [], "gas": [], "holes": []}
    species = dict(disc="stars", bulge="stars", young="stars", gas="gas", holes="holes")
    for kind, family in species.items():
        particles[family].extend(dict(id=f"{i:032x}", mass=m, xyz=v)
                                 for i, m, v in zip(names[kind].tolist(), mass[kind].tolist(),
                                                    (pos[kind]+OFFSET).tolist(), strict=True))
    observed = apertures(SIDE, halos, particles)
    del particles
    # Independent distances in original kpc, with no periodic wrapping or spatial bins.
    pairs = observed["pairs"]
    by_id = {p["leader"]: p for p in pairs}
    targets = []
    for halo in halos:
        q = by_id[halo["leader"]]
        c = np.array(halo["centre"]) - OFFSET
        q.update(offset_kpc=float(np.linalg.norm(c)), centre_kpc=(c+centre).tolist(),
                 dm_count=halo["fof"]["count"], dm_ids=halo["ids"], exclusive={})
        targets.append((q["leader"], c, halo["r90"]))
    field = {}
    overlaps = dict.fromkeys(observed["inventory"], 0)
    overlap_ids = {}
    for k, family in species.items():
        best = np.full(len(pos[k]), np.inf)
        owner = np.full(len(best), -1, dtype=np.int64)
        hits = np.zeros(len(best), dtype=int)
        for key, c, r in sorted(targets):
            d = np.linalg.norm(pos[k] - c, axis=1)
            inside = d <= r
            if k == "gas":
                by_id[key]["uncertain_gas"] = component(abs(d-r) <= fuzz, mass[k])
            hits += inside
            choose = inside & (d/r < best)
            owner[choose], best[choose] = key, d[choose]/r
        overlaps[family] += int(np.count_nonzero(hits > 1))
        overlap_ids[k] = [dict(id=int(names[k][i]), owner=int(owner[i]))
                          for i in np.flatnonzero(hits > 1)]
        field[k] = component(owner == -1, mass[k])
        for pair in pairs:
            pair["exclusive"][k] = component(owner == pair["leader"], mass[k])
    for family, inv in observed["inventory"].items():
        keys = [k for k in species if species[k] == family]
        check(inv["field"], sum(field[k]["mass"] for k in keys), family)
        require(inv["overlap_count"] == overlaps[family], "overlap")
        for pair in pairs:
            check(pair[family], sum(pair["exclusive"][k]["mass"] for k in keys), family)
    primary = closest = None
    if pairs:
        primary = min(pairs, key=lambda p: (-p["dm_fof"], p["leader"]))["leader"]
        closest = min(pairs, key=lambda p: (p["offset_kpc"], p["leader"]))["leader"]
    return dict(evidence=evidence, census=result, bulge_kpc=centre.tolist(), spheres=spheres,
                fof=stats, primary=primary, closest=closest, field=field, observer=observed,
                overlaps=overlap_ids, units="physical kpc and 1e10 Msun", time_gyr=rows[-1]["gyr"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("--list", action="store_true")
    args = cli.parse_args()
    if args.list:
        for name, *_, proof in cases():
            print(name, proof["workflow"])
    else:
        results = {}
        for name, *params in cases():
            results[name] = reduce_case(args.root / name, *params)
            print(name, "verified", file=sys.stderr)
        print(json.dumps(results, sort_keys=True, indent=2, allow_nan=False))
