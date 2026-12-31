"""Join native solver histories and coeval carrier exports for the 4³ fixture only."""
import csv
import hashlib
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from observers import check, digest, observe, require
from parent_halo import Catalogue, Particle, distance

ENDS = {"launch": (.0100001, .0100002), "dense": (.0100001, .0100002), "seed": (.0100001, .0100002),
        "active": (.0101, .010101, .010102)}
H = .678
UNIT = 1e10 / H
BOX = 50.
YEAR = 31557600.
VOLUME = (BOX / H)**3
GAS = .0482 * 3 * 100**2 * BOX**3 / (8 * math.pi * 43.0187083681447)


def save(path, data):
    path.write_text(json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n")


def proper(a, b):
    # Analytic age difference in flat matter + Lambda. Avoid subtracting close ages.
    u = math.sqrt(.692 / .308) * a**1.5
    delta = u * math.expm1(1.5 * math.log1p((b-a) / a))
    v = u + delta
    sinh_diff = delta * (v + u) / (v * math.hypot(1, u) + u * math.hypot(1, v))
    return 2 * math.asinh(sinh_diff) * 3.085677581491367e19 / (3 * math.sqrt(.692) * 100 * H)


def fof(dark):
    # Exhaustive periodic links on 64 points. Labels are local DM counters.
    labels = [int(p["id"], 16) for p in dark]
    for i, p in enumerate(dark):
        for j in range(i):
            if distance(p["xyz"], dark[j]["xyz"], BOX) <= .2 * BOX / 4:
                old, new = max(labels[i], labels[j]), min(labels[i], labels[j])
                labels = [new if k == old else k for k in labels]
    rows = [Particle(int(p["id"], 16), p["mass"], tuple(p["xyz"]), labels[i], "uniform")
            for i, p in enumerate(dark)]
    cat = Catalogue(rows, BOX, 64)
    return cat.catalogue(), max(map(len, cat.members.values()))


def live(root, a):
    checkpoint = (root / "box" / f"a-{a}.bin").read_bytes()
    require(hashlib.sha256(checkpoint[:-32]).digest() == checkpoint[-32:], "checkpoint digest")
    groups = {k: [] for k in ("dm", "gas", "stars", "holes")}
    metals = {k: [] for k in groups}
    identities = {}
    with (root / f"live-{a}.tsv").open() as stream:
        epoch, step, elapsed, repeated = stream.readline().split()
        require(float(epoch) == a, "live epoch")
        for row in csv.DictReader(stream, delimiter="\t"):
            k, key = row["kind"], row["id"]
            start = {"gas": 0, "dm": 64, "stars": 128, "holes": 2**64}[k]
            require(key == f"{start + len(groups[k]):032x}", "not the fixed G3 identity")
            mass = float(row["mass"])
            groups[k].append(dict(id=key, mass=mass, xyz=[float(row[x]) for x in "xyz"]))
            if k != "dm":
                metals[k].append(float(row["metals"]))
            if k == "stars":
                identities[key] = (row["parent"], int(row["birth_step"]), float(row["birth_a"]),
                                   float(row["birth_s"]), mass, float(row["metals"]))
    require(len(groups["dm"]) == len(groups["gas"]) == 64 and len(groups["holes"]) <= 1,
            "wrong fixture")
    haloes, largest = fof(groups.pop("dm"))
    info = dict(a=a, step=int(step), elapsed=float(elapsed), repeated=int(repeated),
                largest_dm_group=largest, retained=len(haloes))
    totals = {k: math.fsum(p["mass"] for p in v) for k, v in groups.items()}
    return info, haloes, groups, totals, math.fsum(map(math.fsum, metals.values())), identities


def prepare(root, case):
    meta = dict(run=case, side=4, box=BOX, units="1e10 Msun/h, comoving Mpc/h")
    spec = dict(**meta, start_a=.01, h=H, holes=case in ("active", "seed"), winds=case != "dense",
                initial_baryons=live(root, .01)[3]["gas"], segments=["box"], snapshots=[])
    for a in ENDS[case]:
        info, halos, particles, *_ = live(root, a)
        epoch = dict(meta, a=a, step=info["step"])
        hp, pp = f"halos-{a}.json", f"particles-{a}.json"
        save(root / hp, dict(meta=epoch, halos=halos))
        save(root / pp, dict(meta=epoch, particles=particles))
        spec["snapshots"].append(dict(a=a, step=info["step"], halos=hp, particles=pp))
    save(root / "manifest.json", dict(runs=[spec]))


def native(root, name):
    with (root / "box" / (name + ".tsv")).open() as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def audit_rates(raw, births, source):
    maxima = {}
    previous = .01
    increments = []
    for row, obs in zip(raw, source["epochs"], strict=True):
        a, step = float(row["a"]), int(row["step"])
        dt = proper(previous, a)
        previous = a
        sampled = math.fsum(float(b["mass"]) for b in births if int(b["step"]) == step)
        locked = float(row["expected_sfr_msun_yr"]) / VOLUME
        expected = dict(formed=locked/.9, expected=locked, returned=locked/9,
                        drawn=sampled * UNIT * YEAR / dt / VOLUME)
        increments.append((dt, expected))
        require(obs["a"] == a and obs["step"] == step, "observer epoch")
        for key, x, y in [("time", obs["dt_s"], dt)] + [
                (k, obs["interval_density"][k], v) for k, v in expected.items()]:
            check(x, y, key)
            maxima[key] = max(maxima.get(key, 0), abs(x-y) / abs(y) if y else abs(x))
    duration = proper(.01, previous)
    check(source["epochs"][-1]["elapsed_s"], duration, "elapsed")
    for k, rate in source["mean_density"].items():
        check(rate, math.fsum(dt * d[k] for dt, d in increments) / duration, k)
    return maxima


def audit_transfers(root, case, raw, source, mass):
    holes = native(root, "holes") if case in ("active", "seed") else [None] * len(raw)
    winds = native(root, "winds") if case != "dense" else [None] * len(raw)
    spent, launched, events, seeded, accreted = 0., 0., 0, [], []
    residuals = []
    for row, h, w, epoch in zip(raw, holes, winds, source["epochs"], strict=True):
        if h:
            seeded.append(float(h["seeded_step"]))
            accreted.append(float(h["accreted_step"]))
            check(math.fsum(seeded), float(h["seeded"]), "seed sum")
            check(math.fsum(accreted), float(h["accreted"]), "accretion sum")
            check(float(h["heat_step"]), .005 * 299792.458**2 * accreted[-1], "feedback")
            check(float(h["heat"]), .005 * 299792.458**2 * math.fsum(accreted), "total heat")
        if w:
            check(float(w["earned_J"]), float(w["spent_J"]) + float(w["pending_J"]), "wind")
            check(epoch["kicked_msun"], float(w["launched_kg"]) * 6.67430e-11 / 1.3271244e20,
                  "kicks")
            spent, launched, events = float(w["spent_J"]), epoch["kicked_msun"], int(w["events"])
            require(events == epoch["kick_events"], "kick count")
            if case == "launch":
                expected_kg = float(row["expected"]) * UNIT * 1.3271244e20 / 6.67430e-11
                require(float(w["loading"]) == 1e8 and float(w["fraction"]) == .25, "wind setup")
                check(spent, float(w["launched_kg"]) * float(w["earned_J"]) / (1e8 * expected_kg),
                      "launch debit")
        total = math.fsum([float(row["gas"]), float(row["drawn"]), *seeded, *accreted])
        check(total / mass, 1, "gas change versus transfers")
        residuals.append((total - mass) / mass)
    if case == "launch":
        require(events > 0 and spent > 0 and launched > 0, "missing wind launch")
    return holes, dict(seed=math.fsum(seeded), accreted=math.fsum(accreted), wind_events=events,
                       kicked_msun=launched, spent_j=spent, max_transfer_residual=max(map(abs, residuals)))


def check_archive(root, case):
    manifest = root / "manifest.json"
    spec, = json.loads(manifest.read_bytes())["runs"]
    stored = json.loads((root / "observed.json").read_bytes())
    require(stored["manifest"] == digest(manifest), "manifest mismatch")
    result = observe(spec, root)
    require(stored["runs"] == [result], "CLI does not match replay")
    source = result["source"]
    segments = [f"part-{i+1}" for i in range(len(ENDS[case]))]
    for file in (root / "box").glob("*.tsv"):
        previous = b""
        for folder in segments:
            current = (root / folder / file.name).read_bytes()
            require(current.startswith(previous), f"history rewrite {file}")
            previous = current
        require(previous == file.read_bytes(), "final history changed")
    overlap = observe(dict(spec, segments=segments), root)
    require(source == overlap["source"] and result["snapshots"] == overlap["snapshots"],
            "overlapping prefixes changed measurement")
    initial, _, _, m0, z0, _ = live(root, .01)
    mass = m0["gas"]
    check(mass, GAS, "initial analytic")
    require(initial["step"] == 0 and not m0["stars"] and not m0["holes"], "initial state")
    raw, births = native(root, "sources"), native(root, "births")
    require(source["verified_births"] and len(raw) == source["epochs"][-1]["step"], "incomplete")
    maxima = audit_rates(raw, births, source)
    holes, transfers = audit_transfers(root, case, raw, source, mass)
    output = []
    for i, (a, snap) in enumerate(zip(ENDS[case], result["snapshots"], strict=True)):
        info, halos, groups, counts, metals, ids = live(root, a)
        step = info["step"]
        epoch, row, h = source["epochs"][step-1], raw[step-1], holes[step-1]
        require(a == epoch["a"] and info["elapsed"] == epoch["elapsed_s"], "snapshot time")
        hp, pp = root / f"halos-{a}.json", root / f"particles-{a}.json"
        require(json.loads(hp.read_bytes())["halos"] == halos and
                json.loads(pp.read_bytes())["particles"] == groups, "wrong live catalogues")
        prefix = [b for b in births if int(b["step"]) <= step]
        require(len(prefix) == len(ids), "birth catalogue size")
        for b in prefix:
            require(int(b["parent"], 16) < 64 and ids[b["id"]] == (
                b["parent"], int(b["step"]), float(b["a"]), float(b["elapsed_s"]),
                float(b["mass"]), float(b["metals"])), "birth identity")
        for k, m in counts.items():
            check(snap["inventory"][k]["total"], m, k)
        check(metals, z0 + float(row["new_metals"]), "gas + stars + hole metals")
        check(float(row["new_metals"]), .02 * float(row["expected"]), "yield")
        residual = (math.fsum(counts.values()) - mass) / mass
        check(residual, 0, "live closure")
        check(epoch["residual_msun"] / UNIT / mass, residual, "observer closure")
        host = None
        if h:
            hole, = groups["holes"]
            radius = (1 if case == "seed" else 245) / (1000 * a)
            host = math.fsum(p["mass"] for p in groups["stars"]
                             if math.dist([math.remainder(x-y, BOX) for x, y in
                                           zip(p["xyz"], hole["xyz"])], [0, 0, 0]) <= radius)
            check(host, float(h["host_stars"]), "stellar aperture")
            check(host * UNIT, epoch["hole_ledger_msun"]["aperture_stars"], "observer aperture")
            check(float(h["seeded"]), .002, "seed mass")
            active = case == "active"
            require(float(h["active_since"]) == (ENDS[case][0] if active else 0), "activation")
            require((float(h["accreted_step"]) > 0) == (active and i > 0), "active growth")
        output.append(dict(**info, masses=counts, stars=len(ids), aperture_stars=host,
                           fractional_residual=residual, metal_residual=metals-z0-float(row["new_metals"]),
                           drawn=epoch["cumulative_msun"]["drawn"] / UNIT,
                           formed=epoch["cumulative_msun"]["formed"] / UNIT))
    require(output[-1]["step"] == len(raw), "missing endpoint")
    return dict(case=case, steps=len(raw), initial_gas=mass, epochs=output,
                duration_s=source["epochs"][-1]["elapsed_s"], mean_density=source["mean_density"],
                max_interval_discrepancy=maxima, **transfers)
