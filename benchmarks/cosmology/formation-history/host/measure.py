"""Reconstruct the physical inventories and clock comparisons from REANA state archives."""
import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from math import fsum, isfinite
from pathlib import Path
import re
from struct import iter_unpack, unpack_from
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]/"scripts"))
import cosmic_formation as rates
import cosmic_groups as groups
import cosmic_profile
from parent import COUNT, H, WIDTH, match, require, separation
from run import CASES, epochs


def digest(b):
    return sha256(b).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def field(output, name):
    text, = [line[len(name)+1:] for line in output.splitlines() if line.startswith(name+" ")]
    return json.loads(text)


def physical(data, ranks):
    """Decode aligned C3part03 fixed gas and dark rows after snapshot() checks page digests."""
    require(COUNT % (1024*ranks) == 0, "registered layout")
    cursor = 2048
    for fmt in ("<15d", "<7d"):
        stride = 256*(120 if fmt == "<15d" else 56)
        for _ in range(COUNT//256):
            yield from iter_unpack(fmt, data[cursor:cursor+stride])
            cursor += stride+32


def gas_summary(data, meta, bodies, host):
    """Use stored total energy and canonical momenta. Never add the debt to pressure."""
    a = meta["a"]
    index = groups.Neighbors(bodies["dark"], WIDTH)
    threshold = unpack_from("<d", data, 272+16)[0]
    mass, length = unpack_from("<2d", data, 88+11*8)
    require(isfinite(mass) and isfinite(length) and mass > 0 and length > 0, "box units")
    factor = mass/(a*length)**3
    thermal, debt, volume, dense, host_heat = [], [], [], [], []
    host_mass = []
    peak = 0.
    reader = physical(data, meta["ranks"])
    for i in range(COUNT):
        r = next(reader)
        m, energy, _, v = r[3:7]
        u = energy-.5*fsum(t*t for t in r[7:10])/m
        require(all(map(isfinite, r)) and m > 0 and u > 0 and v > 0 and r[-1] >= 0,
                f"physical cell {i}")
        thermal.append(u)
        debt.append(r[12])
        volume.append(v)
        rho = m/v*factor
        peak = max(peak, rho)
        if rho > threshold:
            dense.append(m)
        _, owner = min(index.near(r[:3]), default=(None, None))
        if owner is not None and index.labels[owner] == host["leader_dark_row"]:
            host_heat.append(u)
            host_mass.append(m)
    require(abs(fsum(host_mass)/host["mass"]["gas"]-1) < 1.e-12, "attached gas")
    require(abs(fsum(volume)/WIDTH**3-1) < 1.e-9, "volume closure")
    return dict(thermal=fsum(thermal), debt=fsum(debt), volume=fsum(volume),
                peak_density_kg_m3=peak, threshold_kg_m3=threshold,
                above_threshold=len(dense), dense_mass=fsum(dense),
                host_specific_heat_km2_s2=fsum(host_heat)/fsum(host_mass)/a**2)


def table(t):
    return list(csv.DictReader(StringIO(t), delimiter="\t"))


def clocks(progress):
    pattern = (r"^particle-blocks step=(\d+) a=(\S+) dark=(\[.*?\]) stars=(\[.*?\]) "
               r"hole=(None|Some\(\d+\)) kicks=(\[.*?\]) drifts=(\d+)$")
    rows = []
    for m in re.finditer(pattern, progress, re.M):
        step, a, dm, stars, bh, kicks, intervals = m.groups()
        dark = json.loads(dm)
        require(sum(dark) == COUNT, "particle bins")
        rows.append(dict(step=int(step), a=float(a), dark=dark, stars=json.loads(stars),
                         hole=None if bh == "None" else int(bh[5:-1]),
                         kicks=json.loads(kicks), intervals=int(intervals)))
    return rows


def inspect(case, record, state, parent):
    text = record["progress"]
    n, eta, end = CASES[case]
    start, seed_time, expected = epochs(case)
    require(parent["a"] == start and parent["parent"] == expected, "parent identity")
    profile = cosmic_profile.read(text)
    require(profile["ranks"] == n and profile["threads"] == [1]*n, "MPI configuration")
    manifest = field(text, "FILES")
    sha, size = re.findall(r"^OUTPUT state.zip (\w+) (\d+)$", text, re.M)[0]
    require(digest(state.read_bytes()) == sha and state.stat().st_size == int(size), "state.zip")
    with zipfile.ZipFile(state) as z:
        native = f"a-{start}.bin" if case.endswith("transfer") else "restart.bin"
        data = z.read(native)
        tables = {k: z.read(k).decode("ascii") for k in z.namelist() if k != native}
        require(all(digest(v.encode("ascii")) == manifest[k] for k, v in tables.items())
                and digest(data) == manifest[native] == manifest["a-"+end+".bin"], "physical inventory")
    meta, bodies = groups.snapshot(data)
    require(meta["a"] == float(end) and meta["ranks"] == n and meta["h"] == H and
            meta["box_mpc_h"] == WIDTH and unpack_from("<Q", data, 360)[0] == 2, "box identity")
    require(unpack_from("<Qdd", data, 8) == ((2, eta, 8.) if eta else (0, 0., 0.)), "clock")
    names = parent["dark_members"]
    lead, members, retained = match(bodies, names)
    report = groups.catalogue(bodies, WIDTH)
    host = next(group for group in report["groups"] if group["leader_dark_row"] == lead)
    gas = gas_summary(data, meta, bodies, host)
    histories = [line.split("\t") for line in tables["history.tsv"].splitlines()]
    require(int(histories[-1][1]) == meta["steps"] and float(histories[-1][0]) == meta["a"],
            "history endpoint")
    require(abs(gas["thermal"]/float(histories[-1][3])-1) < 1.e-9, "thermal sum")
    result = dict(state=meta, host=host, dark_members=members, retained=retained,
                  original_count=len(names), retention=retained/len(names),
                  groups=report, gas=gas, snapshot=manifest[native],
                  normalized_momentum=float(histories[-1][9]), source_steps=clocks(text),
                  driver_s=profile["phases"]["all"]["max_ns"]/1.e9,
                  domains=profile["domains"], peak_rank_bytes=profile["peak_rank_bytes"])
    if case.endswith("transfer"):
        require(members == names and report == parent["groups"], "starting catalogue")
        result["transfer"] = field(text, "TRANSFER")
        return result, tables
    inventory = rates.measure(StringIO(tables["sources.tsv"]),
                              [StringIO(tables[k]) for k in rates.birth_files(tables)],
                              StringIO(tables["holes.tsv"]), H, WIDTH,
                              parent["groups"]["all_rows"]["mass"]["gas"])
    require(inventory["history"][-1]["step"] == meta["steps"], "source history length")
    end_mass = report["all_rows"]["mass"]
    error = abs(fsum(end_mass[k] for k in ("gas", "stars", "bh"))
                /parent["groups"]["all_rows"]["mass"]["gas"]-1)
    events = table(tables["holes.tsv"])
    seeded = [v for v in events if float(v["seeded_step"]) > 0]
    require(len(seeded) == 1 and float(seeded[0]["a"]) == seed_time, "seed timing")
    seed = [float(seeded[0][q]) for q in "xyz"]
    source = table(tables["sources.tsv"])[-1]
    winds = table(tables["winds.tsv"])
    require(len(winds) == len(events) == meta["steps"], "source tables")
    result.update(rates=inventory, baryon_error=error, seed=seed,
                  formed=float(source["formed"]), returned=float(source["returned"]),
                  expected=float(source["expected"]), drawn=float(source["drawn"]),
                  accreted=float(events[-1]["accreted"]), wind=winds[-1],
                  sink_drift_mpc_h=separation(seed, bodies["bh"][0][1]),
                  seed_distance_initial_anchor=separation(seed, parent["position"]),
                  cooled=float(source["cooled"]), heated=float(source["heated"]),
                  activated=float(events[-1]["active_since"]) > 0,
                  passed=retained >= .9*len(names) and max(error, inventory["max_relative_baryon_error"]) < 1.e-9
                  and host["count"]["bh"] == 1)
    return result, tables


def steps(tables):
    # Timing and the extra write at the intermediate epoch are observational.
    return {int(cols[1]): cols[:-1] for cols in
            (line.split("\t") for line in tables["history.tsv"].splitlines())}


def continuity(results, tables):
    fast, before, after = [results[k] for k in ("adaptive", "prefix", "resume")]
    ta, tb, tc = [tables[k] for k in ("adaptive", "prefix", "resume")]
    rows = {k: ta.get(k) == tc.get(k) for k in ta.keys() | tc.keys() if k != "history.tsv"}
    first, continued = steps(ta), steps(tc)
    common = first.keys() & continued.keys()
    check = {
        "prefix_tables": all(tc[k].startswith(v) for k, v in tb.items()),
        "common_history": all(first[k] == continued[k] for k in common),
        "only_extra_seeding_sample": set(first) <= set(continued) and
        (continued.keys()-first.keys()) <= {before["state"]["steps"]},
        "same_tables": all(rows.values()),
        "same_snapshot": fast["snapshot"] == after["snapshot"],
        "same_clocks": fast["source_steps"] == before["source_steps"]+after["source_steps"],
    }
    return dict(passed=all(check.values()), checks=check, tables=rows,
                common_steps=sorted(common), extra_samples=sorted(continued.keys()-first.keys()))


def restart_payload(data):
    """Hash native rows separately from page digests, which also bind the header."""
    cursor = 2048
    states = {}
    for kind, width in (("gas", 120), ("dark", 56)):
        sha = sha256()
        for _ in range(COUNT//256):
            sha.update(data[cursor:cursor+256*width])
            cursor += 256*width+32
        states[kind] = sha.hexdigest()
    require(len(data) == cursor, "restart comparison requires the star-free 64³ layout")
    return states


def compare_restart(folder, results, tables):
    pair = {}
    for k in ("adaptive", "resume"):
        with zipfile.ZipFile(folder/k/"state.zip") as z:
            data = z.read("restart.bin")
        require(digest(data) == results[k]["snapshot"], "restart digest")
        pair[k] = data
    left, right = pair.values()
    header = {str(i): [unpack_from("<d", p, i)[0] for p in (left, right)]
              for i in range(0, 2016, 8) if left[i:i+8] != right[i:i+8]}
    a, b = [table(tables[k]["sources.tsv"]) for k in pair]
    changes = {x["step"]: {field: [x[field], y[field]] for field in x if x[field] != y[field]}
               for x, y in zip(a, b, strict=True)}
    return dict(native_rows={k: restart_payload(p) for k, p in pair.items()},
                differing_header_offsets=header, differing_source_fields=changes)


def trajectory(left, right, n):
    """Compare by unchanged identity, using minimum-image positions and canonical velocities."""
    output = {}
    a, b = physical(left, n), physical(right, n)
    for name in ("gas", "dark"):
        dx, du, dm = [], [], []
        for _ in range(COUNT):
            p, q = next(a), next(b)
            if name == "dark":
                x, y = p[1:4], q[1:4]
                u, v = p[4:7], q[4:7]
                m, w = p[0], q[0]
            else:
                x, y = p[:3], q[:3]
                m, w = p[3], q[3]
                u, v = [k/m for k in p[7:10]], [k/w for k in q[7:10]]
            dx.append(separation(x, y)**2)
            du.append(fsum((l-r)**2 for l, r in zip(u, v)))
            dm.append(abs(m-w))
        output[name] = dict(rms_position_mpc_h=(fsum(dx)/COUNT)**.5,
                            rms_canonical_km_s=(fsum(du)/COUNT)**.5,
                            absolute_mass_difference=fsum(dm))
    return output


def archive(folder, records, parent):
    prefix = "z4" if parent["a"] == .2 else ""
    require(set(records) == {case for case in CASES if case.startswith("z4") == bool(prefix)},
            "registered MPI inventory")
    results, tables = {}, {}
    for case, record in records.items():
        path = folder/case/"state.zip"
        results[case], tables[case] = inspect(case, record, path, parent)
    def endpoint(case):
        with zipfile.ZipFile(folder/case/"state.zip") as z:
            return z.read("restart.bin")
    reference = endpoint(prefix+"refined")
    diff = {k: trajectory(endpoint(prefix+k), reference, CASES[prefix+k][0]) for k in ("shared", "adaptive")}
    output = dict(cases=results, tables=tables, versus_refined=diff)
    if not prefix:
        output["restart"] = continuity(results, tables)
        output["restart_payload"] = compare_restart(folder, results, tables)
    return output


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, help="directory with CASE/state.zip for each MPI case")
    cli.add_argument("--z4", action="store_true", help="use the dense parent")
    args = cli.parse_args()
    evidence = HERE/"dense/evidence" if args.z4 else HERE/"evidence"
    measured = archive(args.folder, read(evidence/"runs.json"),
                       read(evidence/("z4.json" if args.z4 else "parent.json")))
    print(json.dumps(measured, sort_keys=True, indent=2, allow_nan=False))
