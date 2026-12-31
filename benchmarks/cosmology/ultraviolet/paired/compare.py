"""One REANA reduction of the registered paired experiment."""
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean
import sys


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def delta(test, control):
    return None if control == 0 else (test-control)/control


def values(v):
    units = 1e10/.678
    flow = v["rates"]
    return dict(thermal=v["thermal"], formed_msun=v["sources"]["formed"]*units,
                gas_fraction=v["gas_fraction"], gas_metals_msun=v["gas_metals"]*units,
                stellar_msun=v["stellar"]*units, black_hole_msun=v["bh"]*units,
                expected_msun=v["sources"]["expected"]*units,
                sfr_density=flow["mean_rates"]["formed"], stars=v["stars"],
                dense_cells=v["dense_cells"], heated=v["sources"]["heated"],
                cooled=v["sources"]["cooled"], accreted_msun=flow["mean_rates"]["bh_accreted"]
                * flow["volume_cmpc3"] * flow["duration_years"],
                stellar_birth_epochs=[row["a"] for row in v["history"] if row["drawn_step"]])


def paired(test, control):
    changes = {key: delta(test[key], control[key])
               for key in ("thermal", "formed_msun", "sfr_density", "cooled", "gas_fraction")}
    changes.update(star_difference=test["stars"]-control["stars"],
                   accreted_difference_msun=test["accreted_msun"]-control["accreted_msun"])
    return changes


def write_csv(name, rows):
    with open(name, "w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(cases, reference, source, scope="both"):
    require(scope in ("both", "lower"), "analysis scope")
    require((cases, reference, source) == tuple(map(sha, ("cases.json", "reference.json",
                                                        "compare.py"))), "input digests")
    reports = read("cases.json")
    mpi = reports.pop("mpi")
    require(mpi["run"]["status"] == mpi["status"] == "finished"
            and all(cmd["status"] == 0 for cmd in mpi["commands"]), "verified MPI build")
    fine = read("reference.json")["fine"]["volume"]
    original = [row["a"] for row in fine["history"]]
    clocks = {27: original, 54: [x for a, b in zip([.2]+original, original) for x in ((a+b)/2, b)]}
    parents = {32: "af8461883330280c0d6a83cacc11d2906c5fdd6d6c19edf2608dab7f59af98bf",
               64: "ad00da80139ff88a8ec16dd4b2630e0c45b5b96e21e17953e176166f99f173f8"}
    count = 4 if scope == "lower" else 16
    require(len(reports) == len({r["run"]["name"] for r in reports.values()}) == count,
            "independent trajectories")
    require(len({r["volume"]["threshold_kg_m3"] for r in reports.values()}) == 1, "G3")
    result = dict(cases=cases, reference=reference, source=source, revision=mpi["revision"], scope=scope,
                  clocks=clocks, background=[], refinement=[], runs={}, ensemble={})
    evolution, rows = [], []
    for side, seeds in ((32, (17,)), (64, (17, 18, 19))):
        if side == 64 and scope == "lower":
            continue
        for seed in seeds:
            run = {}
            for n in (27, 54):
                pair = {}
                for mode in ("zero", "fine"):
                    case = ("low-" if side == 32 else "") + mode
                    name = f"pair-{case}-{n}-{seed}"
                    r = reports[name]
                    v, p = r["volume"], r["plan"]
                    require(r["run"]["status"] == "finished" and r["passed"]
                            and p["case"] == case and p["pair"]["seed"] == seed
                            and p["revision"] == mpi["revision"] and p["build"] == mpi["plan"]
                            and p["binary"] == mpi["solver"] and p["ranks"] == 8
                            and p["parent.bin"]["sha256"] == parents[side]
                            and p["pair"]["archive"] == reference, "provenance "+name)
                    require(p["pair"]["epochs"] == clocks[n] == [t["a"] for t in v["history"]]
                            and n == v["steps"] == v["adaptive_updates"]
                            and v["gas_cells"] == v["dark_particles"] == side**3,
                            "epoch alignment "+name)
                    require(v["baryon_error"] <= 1e-9 and v["rates"]["max_relative_baryon_error"] <= 1e-9
                            and v["source_energy_residual"] <= 1e-9 and v["min_cell_thermal"] > 0,
                            "conservation "+name)
                    if mode == "zero":
                        require(v["radiation"] is None and v["sources"]["heated"] == 0., "zero UV")
                    else:
                        require(v["radiation"] == fine["radiation"] and v["max_dex_step"] <= .001+1e-12
                                and v["sources"]["heated"] > 0., "synthetic UV")
                    pair[mode] = v
                    run[n, mode] = result["runs"][name] = values(v)
                    meta = dict(side=side, seed=seed, steps=n, background=mode)
                    for t in v["history"]:
                        evolution.append(dict(**meta, step=int(t["step"]), a=t["a"],
                                              Myr=t["elapsed_s"]/3.15576e13, stars=int(t["stars"]),
                                              formed_msun=t["formed"]*1e10/.678,
                                              cooled=t["cooled"], heated=t["heated"]))
                z, f = pair["zero"], pair["fine"]
                require(z["initial_baryons"] == f["initial_baryons"]
                        and all(x["dt_s"] == y["dt_s"] and x["elapsed_s"] == y["elapsed_s"]
                                for x, y in zip(z["history"], f["history"], strict=True)),
                        "common time and initial mass")
                change = dict(side=side, seed=seed, steps=n, **paired(run[n,"fine"], run[n,"zero"]))
                result["background"].append(change)
                row = dict(side=side, seed=seed, steps=n)
                for mode in ("zero", "fine"):
                    row.update({mode+"_"+k: val for k, val in run[n,mode].items()
                                if k != "stellar_birth_epochs"})
                row.update({"change_"+k: val for k, val in change.items()
                            if k not in ("side", "seed", "steps")})
                rows.append(row)
            for mode in ("zero", "fine"):
                result["refinement"].append(dict(side=side, seed=seed, background=mode,
                                                 **paired(run[54,mode], run[27,mode])))
    replay = {}
    if scope == "both":
        baseline = reports["pair-fine-27-17"]["volume"]
        replay = {k: baseline["rows"][k] == fine["rows"][k] for k in ("gas", "dark", "stars")}
        replay["sources"] = baseline["source_table_sha256"] == fine["source_table_sha256"]
    result["replay"] = replay
    result["matched"] = all(replay.values()) if replay else None
    result["max_baryon_error"] = max(max(r["volume"]["rates"]["max_relative_baryon_error"],
                                         r["volume"]["baryon_error"]) for r in reports.values())
    result["max_energy_error"] = max(r["volume"]["source_energy_residual"] for r in reports.values())
    for n in (clocks if scope == "both" else ()):
        stats = {}
        for key in ("thermal", "formed_msun", "sfr_density", "star_difference"):
            sample = [r[key] for r in result["background"] if r["side"] == 64 and r["steps"] == n]
            present = [v for v in sample if v is not None]
            stats[key] = (dict(count=len(present), mean=mean(present), minimum=min(present),
                               maximum=max(present)) if present else dict(count=0))
        result["ensemble"][n] = stats
    for name, records in (("pairs", rows), ("evolution", evolution)):
        write_csv(name+".csv", records)
        result[name+"_csv"] = sha(name+".csv")
    Path("summary.json").write_text(json.dumps(result, indent=2, sort_keys=True,
                                              allow_nan=False)+"\n")
    print("Replay", replay, "Verified", sha("summary.json"), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
