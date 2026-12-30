#!/usr/bin/env python3
"""Measure comoving mass rates from complete cosmic-box source histories."""
import argparse
from contextlib import ExitStack
from heapq import merge
import json
from math import fsum, isfinite
from pathlib import Path
import re
import sys

YEAR = 31557600.
SOURCES = ("step a z dt_s expected_sfr_msun_yr expected_step drawn_step stars elapsed_s gas "
           "formed returned expected drawn").split()
BIRTHS = "step a elapsed_s id mass".split()
HOLES = "step a mass seeded_step accreted_step seeded accreted".split()
RATES = ("formed", "returned", "expected_locked", "sampled_stars", "bh_accreted")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def equal(x, y, label, scale=0.):
    require(isfinite(x) and isfinite(y) and abs(x-y) <= 1e-11*max(abs(x), abs(y), scale), label)


def rows(stream, fields):
    header = stream.readline()
    require(header.endswith("\n"), "table header")
    names = header.rstrip("\n").split("\t")
    require(len(names) == len(set(names)) and set(fields) <= set(names), "column names")
    columns = [(key, names.index(key)) for key in fields]
    for line in stream:
        values = line.rstrip("\n").split("\t")
        require(line.endswith("\n") and len(values) == len(names), "incomplete table row")
        row = {}
        for key, index in columns:
            x = values[index]
            if key == "id":
                require(re.fullmatch(r"[a-fA-F0-9]{32}", x), "birth ID")
                row[key] = int(x, 16)
            elif key in ("step", "stars"):
                require(re.fullmatch(r"[0-9]+", x), key)
                row[key] = int(x)
            else:
                value = float(x)
                require(isfinite(value) and (key == "z" or value >= 0), "invalid "+key)
                row[key] = value
        yield row


def sampled(events, count, previous, source):
    """Use one open cursor per shard, independent of the number of stars."""
    def masses():
        nonlocal previous
        for _ in range(count):
            event = next(events, None)
            require(event is not None, "missing birth")
            require(event["step"] == source["step"] and event["a"] == source["a"]
                    and event["elapsed_s"] == source["elapsed_s"], "birth epoch")
            require(previous is None or event["id"] == previous+1, "birth sequence")
            require(event["mass"] > 0, "birth mass")
            previous = event["id"]
            yield event["mass"]
    total = fsum(masses())
    equal(total, source["drawn_step"], "birth mass sum")
    return previous


def measure(sources, births, holes, h, length, baryons=None):
    """Read text streams. length is in cMpc/h and optional baryons in 10^10 Msun/h."""
    require(isfinite(h) and h > 0 and isfinite(length) and length > 0, "cosmological units")
    volume = (length/h)**3
    units = 1.e10/h
    require(isfinite(volume) and volume > 0 and isfinite(units), "mass or volume")
    require(baryons is None or (isfinite(baryons) and baryons > 0), "initial baryons")
    require(births, "missing birth files")
    events = merge(*(rows(stream, BIRTHS) for stream in births), key=lambda r: r["id"])
    sinks = rows(holes, HOLES) if holes is not None else iter(())
    elapsed = previous_a = formed = returned = expected = drawn = seed = accreted = 0.
    stars, previous_id, peak = 0, None, 0.
    history = []
    supplied = baryons is not None

    def rates(masses, seconds):
        return {key: mass*units*YEAR/seconds/volume for key, mass in zip(RATES, masses, strict=True)}

    for i, s in enumerate(rows(sources, SOURCES), 1):
        a, dt = s["a"], s["dt_s"]
        require(s["step"] == i and a > previous_a and dt > 0, "source clock")
        equal(s["z"], 1/a-1, "redshift", 1.)
        elapsed += dt
        equal(s["elapsed_s"], elapsed, "physical time")
        require(s["stars"] >= stars, "decreasing star count")
        previous_id = sampled(events, s["stars"]-stars, previous_id, s)
        expected += s["expected_step"]
        drawn += s["drawn_step"]
        equal(expected, s["expected"], "expected mass")
        equal(drawn, s["drawn"], "drawn mass")
        equal(s["expected_step"]*units*YEAR/dt, s["expected_sfr_msun_yr"], "writer SFR")
        formed_step, returned_step = s["formed"]-formed, s["returned"]-returned
        require(formed_step >= 0 and returned_step >= 0, "decreasing cumulative source")
        equal(s["formed"], expected+s["returned"], "prompt return")
        equal(formed_step, s["expected_step"]+returned_step, "interval return", s["formed"])
        hole = added = seeded = 0.
        if holes is not None:
            b = next(sinks, None)
            require(b is not None and b["step"] == i and b["a"] == a, "sink epoch")
            hole, added, seeded = b["mass"], b["accreted_step"], b["seeded_step"]
            accreted += added
            seed += seeded
            equal(seed, b["seeded"], "seed mass")
            equal(accreted, b["accreted"], "accreted mass")
            equal(hole, seed+accreted, "sink inventory")
        mass = fsum((s["gas"], drawn, hole))
        if baryons is None:
            require(mass > 0, "empty baryon inventory")
            baryons = mass
        equal(mass, baryons, "baryon inventory")
        peak = max(peak, abs(mass-baryons)/baryons)
        flux = rates((formed_step, returned_step, s["expected_step"], s["drawn_step"], added), dt)
        history.append(dict(step=i, a=a, redshift=s["z"], dt_years=dt/YEAR,
                            stars=s["stars"], birth_count=s["stars"]-stars, rates=flux,
                            seed_msun=seeded*units, gas_msun=s["gas"]*units,
                            stellar_msun=drawn*units, bh_msun=hole*units))
        stars, previous_a = s["stars"], a
        formed, returned = s["formed"], s["returned"]
    require(history, "no complete source steps")
    require(next(events, None) is None and next(sinks, None) is None, "extra history")
    totals = (formed, returned, expected, drawn, accreted)
    means = rates(totals, elapsed)
    for k in RATES:
        equal(fsum(r["rates"][k]*r["dt_years"] for r in history), means[k]*elapsed/YEAR, "integral "+k)
    return dict(h=h, volume_cmpc3=volume, duration_years=elapsed/YEAR,
                initial_inventory="supplied" if supplied else "first endpoint",
                reference_baryons_msun=baryons*units, max_relative_baryon_error=peak,
                rate_units="Msun yr^-1 cMpc^-3", mean_rates=means, history=history)


def birth_files(names):
    serial = "births.tsv" in names
    shards = sorted(k for k in names if k.startswith("births-rank-") and k.endswith(".tsv"))
    require(serial != bool(shards), "need either serial or distributed births")
    if serial:
        return ["births.tsv"]
    require(shards == [f"births-rank-{i:06}.tsv" for i in range(len(shards))], "rank gap")
    return shards


def read(directory, h, length, baryons=None):
    files = {f.name for f in directory.glob("*.tsv")}
    with ExitStack() as stack:
        def table(name):
            return stack.enter_context((directory/name).open(encoding="ascii", newline=""))
        return measure(table("sources.tsv"), [table(k) for k in birth_files(files)],
                       table("holes.tsv") if "holes.tsv" in files else None, h, length, baryons)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--h", type=float, required=True, help="H0 in units of 100 km/s/Mpc")
    parser.add_argument("--box-mpc-h", type=float, required=True, help="comoving side in Mpc/h")
    parser.add_argument("--baryons", type=float, help="initial mass in 10^10 Msun/h")
    args = parser.parse_args()
    try:
        result = read(args.directory, args.h, args.box_mpc_h, args.baryons)
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    except (OSError, ValueError, OverflowError) as error:
        sys.exit(f"invalid formation history ({error})")
