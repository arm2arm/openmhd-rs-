"""Apply the registered per-seed reduction screen and report heat-placement effects."""
import argparse
import csv
from math import fsum, log
from pathlib import Path
from statistics import mean

from campaign import MODES, SEEDS, SIZES, require
from evidence import GAMMA, PHASES, SPEED, verify
from compare import decision, region

NEW = SEEDS[1:]
PAIRS = (("flow", "quiet"), ("flow", "local"), ("quiet", "quietlocal"), ("local", "quietlocal"))
TERMS = ("log_f", "log_b", "pressure", "transport", "heat", "other", "initial")


def layer(name, n):
    """Absolute initial unperturbed distance in nominal spacings."""
    col = 8*(name//512) + name%8
    return abs(col + .5 - n/2)


def labels(row, n, band):
    result = [name for name in row.cells if layer(name,n) == band]
    require(len(result) == 128, "label inventory")
    return result


def estimate(row, n, band, phase):
    group = labels(row, n, band)
    points = [row.cells[i][phase] for i in group]
    values = {k: mean(q[k] for q in points) for k in points[0]}
    for k in ("F_error", "K_error", "K_up", "p_error", "rho_error", "Bz_error"):
        values[k+"_mae"] = mean(abs(q[k]) for q in points)
        values[k+"_min"] = min(q[k] for q in points)
        values[k+"_max"] = max(q[k] for q in points)
    values["abs_x"] = mean(abs(q["distance"]) for q in points)
    return values


def contrast(a, b, n, band, phase):
    """Signed paired changes of log F and the terms that add to it."""
    terms = []
    for name in labels(a, n, band):
        p, q = a.cells[name][phase], b.cells[name][phase]
        start = log(b.cells[name]["START"]["K"]/a.cells[name]["START"]["K"])
        values = [q["log_f"]-p["log_f"], q["log_b"]-p["log_b"],
                  (p["log_p"]-q["log_p"])/GAMMA,
                  *((q[k]-p[k])/GAMMA for k in ("transport", "heat", "other")), start/GAMMA]
        residual = abs(values[0]-fsum(values[1:]))
        require(residual <= 1e-10, "paired log F budget")
        terms.append([*values, residual])
    return dict({key: mean(x) for key,x in zip(TERMS, zip(*terms))},
                max_residual=max(q[-1] for q in terms))


def endpoint(row):
    core, main = region(row), region(row, "primary")
    f = core["Bz_per_mass"]
    return dict(F_bias=f.bias, F_mae=f.mae, F_rms=f.rms, K=core["entropy"].mae,
                rho=core["rho"].mae, core_Bz=core["Bz"].mae, core_p=core["p"].mae,
                p=main["p"].mae, Bz=main["Bz"].mae,
                shoulder_F=region(row,"shoulder")["Bz_per_mass"].mae)


def partition(row, n):
    """Contributions of the two tracked bands and the rest to the core F moments."""
    snapshot = row.run.snapshots[-1]
    volume, metrics = snapshot.zones["core"]
    f = metrics["Bz_per_mass"]
    total = dict(volume=1., bias=f.bias, mae=f.mae, square=f.rms**2)
    parts = {}
    for band in (.5, 1.5):
        points = [row.cells[i]["END"] for i in labels(row, n, band)]
        require(all(abs(p["x"]) < .3*SPEED*snapshot.time for p in points), "label outside final core")
        samples = [(p["v"]/volume, p["F_error"]) for p in points]
        parts[band] = dict(volume=fsum(w for w,x in samples), bias=fsum(w*x for w,x in samples),
                           mae=fsum(w*abs(x) for w,x in samples), square=fsum(w*x*x for w,x in samples))
    parts["rest"] = {k: v - fsum(part[k] for part in parts.values()) for k,v in total.items()}
    for part in parts.values():
        require(0 < part["volume"] < 1 and abs(part["bias"]) <= part["mae"]+1e-12
                and part["mae"]**2 <= part["volume"]*part["square"]+1e-12, "invalid core split")
    return parts


def screen(rows, seed):
    pairs = {(mode,n): rows[mode,n,seed] for mode in MODES[:2] for n in SIZES}
    return decision(pairs, "quiet")


def shifts(rows, a, b):
    pairs = [(rows[a,192,s],rows[b,192,s]) for s in NEW]
    if any(not x.cells or not y.cells for x,y in pairs):
        return None
    return {k: [endpoint(y)[k]-endpoint(x)[k] for x,y in pairs] for k in endpoint(pairs[0][0])}


def report(rows):
    states = [s for r in rows.values() for s in r.run.snapshots]
    print("Successful histories", sum(bool(r.cells) for r in rows.values()),
          "labels", sum(len(r.cells) for r in rows.values()),
          "re-exits", sum(r.exits for r in rows.values()))
    for key in ("mass", "momentum", "energy", "fit", "face", "ratio", "failed", "linear", "retries"):
        print("max |"+key+"|", max(abs(getattr(s, key)) for s in states))
    print("min density and pressure", min(s.rho_min for s in states), min(s.p_min for s in states))
    for k in sorted({k for r in rows.values() for k in r.worst}):
        print("max", k, max(r.worst.get(k, 0) for r in rows.values()))
    paths = [track for r in rows.values() for track in r.cells.values()]
    if paths:
        print("max other", max(abs(p["other"]) for t in paths for p in t.values()))
        print("latest crossing in spacings", max(t["POST"]["travel"] for t in paths))
    for (mode,n,seed), row in rows.items():
        if not row.cells:
            print(mode, n, seed, "GUARD STOP", row.run.stop)
            continue
        e = endpoint(row)
        print(mode, n, seed, "F signed/MAE/RMS, core K/Bz, primary p/Bz MAE (%)",
              *(f"{100*e[k]:.5f}" for k in ("F_bias","F_mae","F_rms","K","core_Bz","p","Bz")))
    for seed in SEEDS:
        failed = screen(rows, seed)
        print("Replay" if seed == 11 else "Held out", seed, "FAIL" if failed else "PASS", *failed)
    print("Repeatable screen", all(not screen(rows, seed) for seed in NEW))
    for a,b in PAIRS[:3]:
        diff = shifts(rows, a, b)
        if diff is None:
            print(b, "incomplete comparison")
            continue
        print(b, "minus", a, "core F MAE shifts (pp)", *(f"{100*d:+.5f}" for d in diff["F_mae"]))
        if b == "quiet":
            print("Repeated core Bz penalty", all(d > 0 for d in diff["core_Bz"]))
        else:
            print("Consistent heat effect", min(diff["F_mae"]) >= .002 or max(diff["F_mae"]) <= -.002)


def export(rows, directory):
    directory.mkdir(exist_ok=True, parents=True)
    data = {"histories": [], "paired": [], "endpoints": [], "regions": [], "partition": []}
    for (mode,n,seed), row in rows.items():
        identity = dict(mode=mode, n=n, seed=seed, stop=row.run.stop)
        for state in row.run.snapshots:
            for zone, (volume, stats) in state.zones.items():
                for key, moments in stats.items():
                    data["regions"].append(dict(identity, t=state.time, step=state.steps, zone=zone,
                                                 volume=volume, metric=key, **moments._asdict()))
        if row.cells:
            data["endpoints"].append(dict(identity, steps=row.steps, calls=row.calls,
                                           switch=float(row.switch[0]), exits=row.exits, **endpoint(row)))
            for layer, part in partition(row,n).items():
                data["partition"].append(dict(identity,layer=layer,**part))
            for band in (.5, 1.5):
                for event in PHASES:
                    data["histories"].append(dict(identity, layer=band, phase=event,
                                                   **estimate(row,n,band,event)))
    for a,b in PAIRS:
        for seed in SEEDS:
            for n in SIZES:
                x, y = rows.get((a,n,seed)), rows.get((b,n,seed))
                if not x or not y or not x.cells or not y.cells:
                    continue
                for band in (.5,1.5):
                    for event in PHASES:
                        data["paired"].append(dict(baseline=a, changed=b, seed=seed, n=n,
                                                   layer=band, phase=event, **contrast(x,y,n,band,event)))
    for key, records in data.items():
        with (directory / (key+".csv")).open("w", newline="") as out:
            if records:
                writer = csv.DictWriter(out, fieldnames=records[0].keys())
                writer.writeheader()
                writer.writerows(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    runs = verify()
    report(runs)
    if args.csv:
        export(runs, args.csv)
