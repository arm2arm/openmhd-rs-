"""Audit gas and stellar metals and compare the four eight-rank UV pairs."""
from math import fsum, isclose
import json
from pathlib import Path
import sys
import tarfile

from radiation import emit, require, sha


ROOT = Path(__file__).resolve().parent
HYDRO = ROOT.parents[1] / "cooling-tables/coupled"
HYDRO_REV = "9f183e1c26bde9713de1dfcef21ff089ef6c7e16"
FIELD_REV = "854d6ffe27fcbd0396327680b526f232f0494408"
UNIT = 1.e10/.678
VOLUME = (50./.678)**3
YEAR = 31557600.
CHANNELS = dict(formed="formed", returned="returned", expected_locked="expected", sampled_stars="drawn")


def measure(run, thermal):
    v = run["volume"]
    case = run["plan"]["case"]
    history = v["history"]
    rates = v["rates"]
    require(v["ranks"] == run["plan"]["ranks"] == 8 and
            v["a"] == .205 and v["steps"] == len(history) > 0 and
            v["gas_cells"] == v["dark_particles"] == (32 if case.startswith("low-") else 64)**3 and
            rates["rate_units"] == "Msun yr^-1 cMpc^-3" and rates["volume_cmpc3"] == VOLUME
            and rates["h"] == .678, "box identity")
    require(run["passed"] and sha(emit(run["plan"])) == run["plan_sha256"]
            and len(run["commands"]) == 1 and run["commands"][0]["status"] == 0
            and thermal["receipt"] == sha(emit(run)) and thermal["case"] == case and
            thermal["checkpoint"] == v["checkpoint"] and thermal["density_kg_m3"] == v["density_kg_m3"]
            and thermal["cells"] == v["gas_cells"], "measurement identity")
    require(v["bh"] == .002 and rates["mean_rates"]["bh_accreted"] == 0., "inactive sink after seed")
    errors, births = [], []
    previous = .2
    for i, (row, step) in enumerate(zip(history, rates["history"], strict=True), 1):
        require(row["step"] == step["step"] == i and previous < row["a"] == step["a"] <= .205 and
                row["dt_s"]/YEAR == step["dt_years"] > 0 and row["stars"] == step["stars"]
                and step["rates"]["bh_accreted"] == 0., "source time")
        previous = row["a"]
        if step["birth_count"]:
            births.append(dict(a=previous, step=i, count=step["birth_count"]))
        gas, stars, produced = (row[k] for k in ("gas_metals", "stellar_metals", "new_metals"))
        require(min(gas, stars, produced) >= 0., "negative metals")
        errors.append(abs(fsum((gas, stars, -produced))))
    last = history[-1]
    require(previous == v["a"] and sum(b["count"] for b in births) == v["stars"]
            and isclose(last["gas_metals"], v["gas_metals"], rel_tol=1.e-10)
            and isclose(last["drawn"], v["stellar"], rel_tol=1.e-10), "endpoint inventory")
    elapsed = fsum(row["dt_s"] for row in history)/YEAR
    require(isclose(elapsed, rates["duration_years"], rel_tol=1.e-12), "duration")
    masses = {}
    for key, quantity in CHANNELS.items():
        mass = VOLUME*fsum(row["dt_years"]*row["rates"][key] for row in rates["history"])
        require(isclose(mass, UNIT*last[quantity], rel_tol=1.e-10)
                and isclose(mass, elapsed*VOLUME*rates["mean_rates"][key], rel_tol=1.e-10),
                "integrated "+key)
        masses[key] = mass
    yield_mass = last["new_metals"]
    peak = max(errors)
    return dict(revision=run["plan"]["revision"], receipt=thermal["receipt"],
                time_years=elapsed, births=births, integrated_msun=masses,
                mean_msun_yr_cmpc3=rates["mean_rates"], metal_yield_msun=yield_mass*UNIT,
                gas_metals_msun=last["gas_metals"]*UNIT, stellar_metals_msun=last["stellar_metals"]*UNIT,
                max_metal_residual_msun=peak*UNIT,
                residual_over_yield=peak/yield_mass if yield_mass else None,
                bh_msun=v["bh"]*UNIT, thermal=v["thermal"], cell_median_K=thermal["temperatures_K"][2],
                mass_mean_K=thermal["mass_mean_K"], peak_density_kg_m3=v["density_kg_m3"][-1],
                cells_above_threshold=v["dense_cells"], stars=v["stars"], gas_fraction=v["gas_fraction"],
                stellar_fraction=v["stellar_fraction"])


def differences(current, reference):
    def contrast(x, y):
        return dict(delta=x-y, relative=(x-y)/abs(y) if y else None)

    values = {k: contrast(current[k], reference[k]) for k in
              ("thermal", "mass_mean_K", "cell_median_K", "gas_metals_msun", "stellar_metals_msun",
               "bh_msun", "peak_density_kg_m3", "gas_fraction", "stellar_fraction", "stars")}
    values["rates"] = {k: contrast(current["mean_msun_yr_cmpc3"][k], reference["mean_msun_yr_cmpc3"][k])
                       for k in CHANNELS}
    return values


def compare():
    inputs, results, pairs = {}, {}, {}

    def read(path):
        data = path.read_bytes()
        inputs[str(path.relative_to(ROOT.parents[1]))] = sha(data)
        return json.loads(data)

    # The sixteen-rank histories may still be running at the time of this comparison.
    # Restrict the input digest to the six matched eight-rank measurements.
    entries = json.loads((ROOT/"temperature/cases.json").read_bytes())
    field_t = {k: v for k, v in entries.items() if k.startswith(("low-", "eight-"))}
    require(len(field_t) == 6, "thermal endpoints")
    inputs["eight_rank_temperatures"] = sha(emit(field_t))
    for low, dirname, folder, group in ((True, "lower", ROOT, "radiation"),
                                        (False, "higher", ROOT/"eight", "resolution")):
        prior = read(HYDRO/dirname/"cases.json")
        measured = read(HYDRO/dirname/"measurements.json")["temperatures"]
        manifest = read(folder/(group+"-cases.json"))
        with tarfile.open(folder/(group+".tar.xz"), "r:xz") as bundle:
            for case in ("zero", "direct", "gridfine"):
                label = ("low-" if low else "")+case
                data = bundle.extractfile(case+".json").read()
                field = json.loads(data)
                evidence = field_t[("low-" if low else "eight-")+case]
                new_t = evidence["measurement"]
                require(manifest[case]["result"] == sha(data) and field["plan"]["revision"] == FIELD_REV
                        and manifest[case]["workflow"]["status"] == evidence["workflow"]["status"] == "finished"
                        and evidence["output"] == sha(emit(new_t)) and field["plan"]["case"] == label
                        and field["plan"]["magnetic_seed"] == 1.e-14, "field inputs")
                results[label] = measure(field, new_t)
                if case == "zero":
                    continue
                old = dict(prior[label])
                original = old.pop("receipt_sha256")
                workflow = old.pop("run")
                entry = measured[label]
                old_t = entry["data"]
                require(original == sha(emit(old)) and old["plan"]["revision"] == HYDRO_REV and
                        workflow["status"] == entry["run"]["status"] == "finished" and
                        entry["sha256"] == sha(emit(old_t)), "archived hydro receipts")
                require(old["commands"][0]["args"]+["--magnetic-seed", "1e-14"] == field["commands"][0]["args"]
                        and old["plan"]["parent.bin"]["sha256"] == field["plan"]["parent.bin"]["sha256"]
                        and old_t["program"] == new_t["program"] and old_t["mode"] == new_t["mode"] == "synthetic",
                        "matched settings")
                a, b = field["volume"], old["volume"]
                require(all(a[k] == b[k] for k in ("radiation", "cooling", "initial_baryons",
                                                   "threshold_kg_m3", "a", "ranks")), "matched volume")
                ref = measure(old, old_t)
                results["hydro-"+label] = ref
                pairs[label] = differences(results[label], ref)
                pairs[label]["interval_counts"] = [a["steps"], b["steps"]]
                pairs[label]["max_epoch_gap_by_step"] = (
                    max(abs(s["a"]-t["a"]) for s, t in zip(a["history"], b["history"], strict=True))
                    if a["steps"] == b["steps"] else None)
    changes = {case: differences(results[case], results["low-"+case])
               for case in ("zero", "direct", "gridfine")}
    return emit(dict(inputs=inputs, cases=results, magnetic_minus_hydro=pairs, fine_minus_coarse_gas=changes))


if __name__ == "__main__":
    result = compare()
    output = ROOT/"budget.json"
    if sys.argv[1:] == ["--collect"]:
        output.write_bytes(result)
    else:
        require(len(sys.argv) == 1 and output.read_bytes() == result, "budget replay")
    print("BUDGET", sha(result))
