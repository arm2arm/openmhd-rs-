"""Verify the paired shock trajectories and apply the registered decision rule."""
import argparse
import csv
from pathlib import Path

import location
from trial import MODES as STARTS, SIZES, receipts, require
from budget import FIELD, PRESSURE, RHO, SPEED, control, profile, reference

MODES = STARTS + location.MODES


def compare_flow(run, previous):
    require(run.gas == previous.gas and run.energy0 == previous.energy0, "flow input")
    largest = 0.
    for a, b in zip(run.snapshots, previous.snapshots):
        require((a.time, a.steps) == (b.time, b.steps), "flow sampling")
        for zone, (volume, stats) in a.zones.items():
            prior_volume, prior = b.zones[zone]
            largest = max(largest, abs(volume/prior_volume-1))
            for key, moments in stats.items():
                largest = max(largest, *(abs(x-y) for x, y in zip(moments, prior[key])))
    require(largest <= 1e-10, "flow replay")
    return largest


def verify():
    packets = receipts()
    extension = location.receipts()
    def body(data, name):
        return data["controls"][name].split(" ... ", 1)[1].split("test result:")[0]

    for name in ("balance", "replay"):
        require(body(packets, name) == body(extension, name), name + " control changed between binaries")
    jump = body(packets, "balance").splitlines()[0].split()
    require(jump[0] == "BALANCE" and tuple(map(float, jump[1:])) == (FIELD, RHO, PRESSURE, SPEED),
            "jump does not match the spatial reference")
    packets["profiles"].update(extension["profiles"])
    test = control(packets["controls"]["replay"])
    require(packets["controls"]["balance"].count("BALANCE ") == 2, "jump and rotation")
    prior = reference()
    rows = {(name, n): profile(f"{name}-{n}", packets["profiles"][f"{name}-{n}"])
            for name in MODES for n in SIZES}
    differences = []
    for n in SIZES:
        flow = rows["flow", n]
        differences.append(compare_flow(flow.run, prior[FIELD,"turn",n]))
        for name in ("fixed", "hold", "park"):
            require(rows[name,n].initial == flow.initial, "different initial gas or field")
        identities = {rows[name, n].initial for name in ("flow","quiet","inner","outer")}
        require(len(identities) == 4, "jitter control unchanged")
        for name, pair in [("flow", "park"), ("fixed", "hold")]:
            a, b = rows[name,n], rows[pair,n]
            require(a.switch == b.switch, f"unmatched start for {name} and {pair} at {n}")
    print("Maximum original-trajectory difference", max(differences))
    probes = [s for row in rows.values() for s in row.probes]
    print(len(probes), "shock restarts,", sum(s.samples for s in probes), "paired cells")
    print("Worst closure and tracer residuals including the control",
          max(s.closure for s in probes+[test]), max(s.budget for s in probes+[test]))
    states = [s for row in rows.values() for s in row.run.snapshots]
    for key in ("mass", "momentum", "energy", "fit", "face", "ratio", "failed", "linear", "retries"):
        print("max |"+key+"|", max(abs(getattr(s, key)) for s in states))
    print("minimum density and pressure", min(s.rho_min for s in states), min(s.p_min for s in states))
    return rows


def region(row, zone="core"):
    require(row.run.stop is None, "no endpoint after a stop")
    return row.run.snapshots[-1].zones[zone][1]


def decision(rows, mode):
    if any(rows[m,n].run.stop is not None for m in ("flow", mode) for n in SIZES):
        return ["incomplete"]
    failed = []
    for n in SIZES:
        baseline, trial = rows["flow",n], rows[mode,n]
        a, b = (region(r)["Bz_per_mass"] for r in (baseline, trial))
        if b.mae >= a.mae:
            failed.append(f"F MAE {n}")
        if n == 192:
            if b.mae > .8*a.mae:
                failed.append("F improvement <20%")
            if b.rms > a.rms:
                failed.append("F RMS")
            for zone, k in [("core", "entropy"), ("primary", "p"), ("primary", "Bz")]:
                if region(trial, zone)[k].mae - region(baseline, zone)[k].mae > .001:
                    failed.append(k + " penalty")
    return failed


def location_effect(rows, n):
    order = ("flow", "inner", "outer", "quiet")
    if any(rows[m,n].run.stop is not None for m in order):
        return None
    a, b, c, d = (region(rows[m,n])["Bz_per_mass"].mae for m in order)
    return (b < c, d-b-c+a)


def show(rows):
    for (mode, n), r in rows.items():
        if r.run.stop is not None:
            print(mode, n, "STOP", r.run.stop)
            continue
        main, core = region(r,"primary"), region(r)
        f = core["Bz_per_mass"]
        print(mode, n, "F signed/MAE/RMS, K/p/Bz MAE (%)",
              *(f"{100*x:.5f}" for x in (*f, core["entropy"].mae, main["p"].mae, main["Bz"].mae)))
    for mode in MODES[1:]:
        failed = decision(rows, mode)
        print(mode, "FAIL" if failed else "PASS", *failed)
    for n in SIZES:
        effect = location_effect(rows, n)
        if effect is not None:
            wins, interaction = effect
            print(n, "inner < outer", wins, "interaction", f"{100*interaction:+.5f} pp")


def export(rows, directory):
    directory.mkdir(exist_ok=True, parents=True)
    datasets = {"moments": [], "steps": [], "spatial": [], "cells": []}
    for (mode, n), row in rows.items():
        group = [mode, n, row.run.stop]
        for s in row.run.snapshots:
            for zone, (volume, stats) in s.zones.items():
                for key, m in stats.items():
                    datasets["moments"].append([*group, s.time, s.steps, zone, volume, key, *m])
        for probe in row.probes:
            for key, m in probe.values.items():
                datasets["steps"].append([*group, probe.time, probe.dt, probe.samples, key, *m])
        if row.spatial:
            datasets["spatial"].append([*group, row.switch[0], *row.spatial.values()])
            datasets["cells"].extend([*group, *cell] for cell in row.bins)
    headers = {
        "moments": "time outer_steps zone volume metric bias mae rms",
        "steps": "time dt count metric bias mae rms",
        "spatial": "switch_time count inner_volume inner_error covariance correlation",
        "cells": "x_over_h volume f_error relative_density_error",
    }
    for kind, data in datasets.items():
        with (directory / (kind+".csv")).open("w", newline="") as stream:
            out = csv.writer(stream)
            out.writerow(["mode","n","stop",*headers[kind].split()])
            out.writerows(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    records = verify()
    show(records)
    if args.csv:
        export(records, args.csv)
