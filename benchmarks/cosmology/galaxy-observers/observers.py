"""Measure complete periodic G3 histories and/or coeval DM FoF/particle snapshots."""
import argparse
import csv
import hashlib
import itertools
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "parent-halo"))
from parent_halo import distance, identifier, positive, require

YEAR = 31557600.0
SUN_KG = 1.3271244e20 / 6.67430e-11
FIELDS = {
    "sources": "step a dt_s expected_sfr_msun_yr expected_step drawn_step stars elapsed_s gas formed returned expected drawn",
    "births": "step a elapsed_s id parent mass",
    "winds": "step a events launched_kg",
    "holes": "step a host_stars mass seeded_step accreted_step seeded accreted",
}
CHANNELS = ("formed", "returned", "expected", "drawn")
SPECIES = ("stars", "gas", "holes")


def check(x, y, field):
    require(math.isclose(x, y, rel_tol=1e-10, abs_tol=1e-12), f"{field}: {x} != {y}")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def number(x):
    require(type(x) in (float, int) and math.isfinite(x) and x >= 0, f"invalid quantity {x}")


def entity(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-fA-F0-9]{32}", value), "invalid EntityId")
    return value.lower()


def table(file, name):
    with file.open(newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        keys = reader.fieldnames or []
        require(set(FIELDS[name].split()) <= set(keys) and len(set(keys)) == len(keys),
                f"{file}: missing or duplicate columns")
        last = 0
        for row in reader:
            require(None not in row and all(row.values()), f"{file}: incomplete row")
            parsed = {}
            for k, v in row.items():
                if k in ("id", "parent"):
                    parsed[k] = entity(v)
                    require(parsed[k].startswith("0" * 16), "nonzero G3 namespace")
                elif k in ("step", "stars", "events"):
                    parsed[k] = int(v)
                    identifier(parsed[k])
                else:
                    parsed[k] = float(v)
                    require(math.isfinite(parsed[k]), f"{file}: nonfinite {k}")
            for k in FIELDS[name].split():
                if k not in ("id", "parent"):
                    number(parsed[k])
            step = parsed["step"]
            require(step >= 1 and (step > last or (name == "births" and step == last)),
                    f"{file}: repeated or unordered steps")
            last = step
            yield parsed


def segments(spec, base, files):
    """One directory per append-only part. Allow exact overlap across parts."""
    all_rows = {name: {} for name in FIELDS}
    present = set()
    for folder in spec["segments"]:
        local = set()
        for name, rows in all_rows.items():
            path = base / folder / (name + ".tsv")
            if not path.exists():
                require(name != "sources", f"missing {path}")
                continue
            if name in ("winds", "holes"):
                require(spec[name], f"unexpected {name}")
            present.add(name)
            files[str(Path(folder) / path.name)] = digest(path)
            seen = set()
            for row in table(path, name):
                step = row["step"]
                key = row["id"] if name == "births" else step
                require(key not in seen, f"duplicate {name} key {key}")
                seen.add(key)
                if name == "sources":
                    local.add(step)
                    require(step <= len(rows) + 1, "source gap")
                else:
                    require(step in local, f"orphaned {name}")
                require(key not in rows or rows[key] == row, f"conflicting restart {name} {key}")
                rows[key] = row
        require(local, "empty source segment")
    require(all_rows["sources"], "no history")
    return all_rows, present


def history(spec, base, files):
    positive(spec["h"])
    positive(spec["start_a"])
    for name in ("holes", "winds"):
        require(type(spec[name]) is bool, "declare hole and wind settings")
    initial = spec.get("initial_baryons")
    if initial is not None:
        positive(initial)
    rows, present = segments(spec, base, files)
    birth_steps = defaultdict(list)
    for birth in rows["births"].values():
        positive(birth["mass"])
        birth_steps[birth["step"]].append(birth)

    unit = 1e10 / spec["h"]
    volume = (spec["box"] / spec["h"]) ** 3

    def densities(amounts, seconds):
        return {k: m * unit * YEAR / seconds / volume for k, m in amounts.items()}

    epochs = []
    prev = dict.fromkeys(CHANNELS, 0.0)
    prev.update(a=spec["start_a"], elapsed_s=0.0, stars=0)
    seeded = accreted = kicked = events = 0
    last_hole = 0
    for step, src in rows["sources"].items():
        dt, a = src["dt_s"], src["a"]
        positive(dt)
        require(a > prev["a"] and src["elapsed_s"] > prev["elapsed_s"], "time reversal")
        check(src["elapsed_s"], prev["elapsed_s"] + dt, "elapsed_s")
        changes = {k: src[k] - prev[k] for k in CHANNELS}
        for k, mass in changes.items():
            number(mass)
            if k in ("expected", "drawn"):
                check(mass, src[k + "_step"], k)
                changes[k] = src[k + "_step"]
        check(changes["formed"], changes["returned"] + changes["expected"], "smooth budget")
        check(src["expected_sfr_msun_yr"], changes["expected"] * unit * YEAR / dt, "locked rate")
        added = src["stars"] - prev["stars"]
        require(added >= 0 and (added > 0) == (changes["drawn"] > 0), "birth count")
        if "births" in present:
            births = birth_steps[step]
            require(len(births) == added, "incomplete birth catalogue")
            for b in births:
                require(b["a"] == a and b["elapsed_s"] == src["elapsed_s"], "birth epoch")
            check(math.fsum(b["mass"] for b in births), changes["drawn"], "birth mass")

        hole = rows["holes"].get(step)
        wind = rows["winds"].get(step)
        bh = None if spec["holes"] else 0.0
        assembly = None
        if hole is not None:
            require(hole["a"] == a, "BH epoch")
            for k, old in (("seeded", seeded), ("accreted", accreted)):
                require(hole[k] >= old, f"decreasing {k}")
                if last_hole + 1 == step:
                    check(old + hole[k + "_step"], hole[k], k)
                else:
                    require(hole[k] - old >= hole[k + "_step"] or
                            math.isclose(hole[k] - old, hole[k + "_step"]), k)
            seeded, accreted, last_hole = hole["seeded"], hole["accreted"], step
            bh = hole["mass"]
            check(bh, seeded + accreted, "BH mass")
            assembly = dict(seed=seeded * unit, accreted=accreted * unit,
                            aperture_stars=hole["host_stars"] * unit)
        launched = None if spec["winds"] else 0.0
        if wind is not None:
            require(wind["a"] == a and wind["launched_kg"] >= kicked and
                    wind["events"] >= events, "wind epoch or cumulative debit")
            kicked, events = wind["launched_kg"], wind["events"]
            launched = kicked / SUN_KG
        budget = math.fsum([src["gas"], src["drawn"], bh]) if bh is not None else None
        residual = None if budget is None or initial is None else (budget - initial) * unit
        epochs.append(dict(step=step, a=a, dt_s=dt, elapsed_s=src["elapsed_s"],
                           cumulative_msun={k: src[k] * unit for k in CHANNELS},
                           interval_density=densities(changes, dt),
                           gas_msun=src["gas"] * unit, retained_msun=src["drawn"] * unit,
                           stars=src["stars"], hole_msun=None if bh is None else bh * unit,
                           hole_ledger_msun=assembly, kicked_msun=launched,
                           kick_events=events if wind is not None or not spec["winds"] else None,
                           baryons_msun=None if budget is None else budget * unit,
                           residual_msun=residual))
        prev = src
    result = dict(h=spec["h"], start_a=spec["start_a"], winds_enabled=spec["winds"],
                  holes_enabled=spec["holes"], volume_comoving_mpc3=volume, density_unit="Msun yr^-1 comoving Mpc^-3",
                  initial_msun=None if initial is None else initial * unit,
                  mean_density=densities({k: prev[k] for k in CHANNELS}, prev["elapsed_s"]),
                  verified_births="births" in present, model_mass_loss_msun=0,
                  exported_wind_msun=None, epochs=epochs)
    return result, rows["births"] if "births" in present else None


def coordinates(xyz, box):
    require(len(xyz) == 3 and all(type(x) in (float, int) and 0 <= x < box for x in xyz),
            "require wrapped comoving coordinates")


def apertures(box, halos, particles):
    """Exclusive component sums in native box units. Absent species remain null."""
    positive(box)
    pairs = {}
    for halo in halos:
        key, r, pos = halo["leader"], halo["r90"], halo["centre"]
        identifier(key)
        positive(r)
        positive(halo["fof"]["mass"])
        coordinates(pos, box)
        require(key not in pairs and halo["retained"] is True and
                type(halo["fof"]["count"]) is int and halo["fof"]["count"] >= 64,
                "duplicate or unselected halo")
        pairs[key] = dict(leader=key, dm_fof=halo["fof"]["mass"], r90=r)
    # A bin at least as wide as the largest aperture needs just its periodic neighbours.
    n = max(1, int(box / max((p["r90"] for p in pairs.values()), default=box)))

    def cell(pos):
        return tuple(min(n - 1, int(x / box * n)) for x in pos)

    bins = defaultdict(list)
    for halo in halos:
        bins[cell(halo["centre"])].append(halo)
    fields, seen = {}, set()
    require(set(particles) <= set(SPECIES), "unknown component")
    for kind in SPECIES:
        items = particles.get(kind)
        if items is None:
            fields[kind] = None
            for pair in pairs.values():
                pair[kind] = None
            continue
        require(type(items) is list, "expected particle array")
        groups = defaultdict(list)
        overlap = 0
        for p in items:
            key, m, x = entity(p["id"]), p["mass"], p["xyz"]
            positive(m)
            coordinates(x, box)
            require(key not in seen, f"duplicate carrier {key}")
            seen.add(key)
            hits = []
            grid = [{(v + j) % n for j in (-1, 0, 1)} for v in cell(x)]
            for index in itertools.product(*grid):
                for halo in bins.get(index, ()):
                    d = distance(x, halo["centre"], box)
                    if d <= halo["r90"]:
                        hits.append((d / halo["r90"], halo["leader"]))
            overlap += len(hits) > 1
            groups[min(hits)[1] if hits else None].append(m)
        for key, pair in pairs.items():
            pair[kind] = math.fsum(groups[key])
        fields[kind] = dict(field=math.fsum(groups[None]), overlap_count=overlap,
                            total=math.fsum(p["mass"] for p in items), count=len(items))
        check(math.fsum([fields[kind]["field"]] + [p[kind] for p in pairs.values()]),
              fields[kind]["total"], kind)
    return dict(pairs=[pairs[k] for k in sorted(pairs)], inventory=fields)


def observe(spec, base=Path(".")):
    positive(spec["box"])
    identifier(spec["side"])
    positive(spec["side"])
    require(type(spec["run"]) is str and spec["run"].strip(), "missing run")
    meta = {k: spec[k] for k in ("run", "side", "box", "units")}
    require(meta["units"] == "1e10 Msun/h, comoving Mpc/h", "units")
    files, snapshots = {}, []
    source = births = None
    if "segments" in spec:
        source, births = history(spec, base, files)
    last = 0.0
    previous_step = -1
    for entry in spec.get("snapshots", []):
        def read(name):
            path = base / entry[name]
            files[entry[name]] = digest(path)
            data = json.loads(path.read_bytes())
            require(data["meta"] == dict(meta, a=entry["a"], step=entry["step"]), "wrong snapshot")
            return data[name]

        a, step = entry["a"], entry["step"]
        positive(a)
        identifier(step)
        require(a > last and step > previous_step, "unordered snapshots")
        last, previous_step = a, step
        halos, particles = read("halos"), read("particles") if "particles" in entry else {}
        result = apertures(spec["box"], halos, particles)
        if source is not None:
            require(1 <= step <= len(source["epochs"]), "unknown source step")
            epoch = source["epochs"][step - 1]
            require(epoch["a"] == a, "wrong source epoch")
            for kind, field in zip(SPECIES, ("retained_msun", "gas_msun", "hole_msun")):
                inv = result["inventory"][kind]
                if inv is not None and epoch[field] is not None:
                    check(inv["total"] * 1e10 / spec["h"], epoch[field], kind)
            if particles.get("stars") is not None:
                require(len(particles["stars"]) == epoch["stars"], "stellar census")
                if births is not None:
                    for p in particles["stars"]:
                        b = births.get(entity(p["id"]))
                        require(b is not None and b["step"] <= step, "unknown star")
                        check(p["mass"], b["mass"], "retained mass")
        snapshots.append(dict(a=a, step=step, **result))
    require(source or snapshots, "no inputs")
    return dict(meta=meta, inputs=files, source=source, snapshots=snapshots)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    path = cli.parse_args().manifest
    runs = json.loads(path.read_bytes())["runs"]
    require(runs and len({s["run"] for s in runs}) == len(runs), "empty or duplicate runs")
    data = [observe(s, path.parent) for s in runs]
    print(json.dumps(dict(manifest=digest(path), runs=data), allow_nan=False, sort_keys=True))
