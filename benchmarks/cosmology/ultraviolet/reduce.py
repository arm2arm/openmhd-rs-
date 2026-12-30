"""One dependent REANA reduction of the registered volume and restart observables."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def compare(a, b):
    return dict(thermal=a["thermal"]/b["thermal"]-1,
                **{k: a["sources"][k]/b["sources"][k]-1
                   for k in ("formed", "expected", "cooled", "heated") if b["sources"][k] > 0})


def summarize(v):
    units = 1.e10/.678
    masses = {k: v["sources"][k]*units for k in ("expected", "formed", "returned", "drawn")}
    return dict(**{k: v[k] for k in (
        "a", "ranks", "steps", "stars", "gas_fraction", "stellar_fraction", "baryon_error",
        "max_dex_step", "source_energy_residual", "dense_cells", "thermal", "sources",
        "checkpoint", "adaptive_updates")}, duration_myr=v["rates"]["duration_years"]/1e6,
        maximum_inventory_error=v["rates"]["max_relative_baryon_error"],
        mass_msun=masses, mean_msun_yr_cmpc3=v["rates"]["mean_rates"],
        density_kg_m3=v.get("density_kg_m3"), specific_j_kg=v.get("specific_thermal_j_kg"),
        gas_metals_msun=v["gas_metals"]*units if "gas_metals" in v else None,
        black_hole_msun=v["bh"]*units)


def main(section, expected, source):
    require(digest("cases.json") == expected and digest("reduce.py") == source, "reduction inputs")
    reports = json.loads(Path("cases.json").read_bytes())
    raw = {}
    revision = reports["root"]["revision"]
    for name, receipt in reports.items():
        require(receipt["run"]["status"] == "finished", name)
        if name in ("root", "mpi"):
            require(receipt["revision"] == revision, "build revision")
            continue
        plan = receipt["plan"]
        build = reports["root" if plan["test"] else "mpi"]
        require(receipt["passed"] and plan["revision"] == revision and
                plan["build"] == build["plan"] and plan["case"] == name, "plan "+name)
        if "volume" not in receipt:
            continue
        require(plan["binary"] == reports["mpi"]["solver"], "executable")
        raw[name.removeprefix("low-")] = receipt["volume"]
    require(len({v["threshold_kg_m3"] for v in raw.values()}) == 1, "fixed G3 density")
    require(len({v["initial_baryons"] for v in raw.values()}) == 1, "starting mass")
    require(len({r["plan"]["parent.bin"]["sha256"] for r in reports.values()
                 if "volume" in r}) == 1, "parent")
    summary = dict(section=section, revision=revision, cases=expected,
                   source=source, summaries={}, threshold=next(iter(raw.values()))["threshold_kg_m3"])
    with open("evolution.csv", "w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        fields = ["step", "a", "z", "stars", "gas", "gas_metals", "formed", "expected", "drawn",
                  "cooled", "heated", "expected_sfr_msun_yr"]
        writer.writerow(["case", "Myr", *fields])
        for name, v in raw.items():
            if name.endswith("transfer"):
                require(v["steps"] == 0 and v["max_volume_change"] <= 1.e-8, name)
                continue
            require(v["a"] == (.202 if name == "prefix" else .205) and
                    v["baryon_error"] <= 1.e-9 and v["rates"]["max_relative_baryon_error"] <= 1.e-9
                    and v["min_cell_thermal"] > 0, "inventory "+name)
            for row in v["history"]:
                writer.writerow([name, row["elapsed_s"]/3.15576e13, *(row[f] for f in fields)])
            summary["summaries"][name] = summarize(v)
    if section == "uv":
        zero, uv, fine, resume = (raw[name] for name in ("zero", "public", "fine", "resume"))
        require(uv["radiation"] == resume["radiation"] == raw["prefix"]["radiation"] ==
                raw["transfer"]["radiation"] and uv["radiation"] != fine["radiation"] and
                zero["radiation"] is None, "UV selection")
        require(reports["resume"]["plan"]["state.zip"]["sha256"] ==
                reports["prefix"]["state_zip"], "prefix archive")
        delta = {k: abs(resume[k]/uv[k]-1) for k in ("gas", "thermal")}
        require((uv["ranks"], resume["ranks"]) == (8, 16) and
                all(uv[k] == resume[k] for k in ("stars", "steps")) and max(delta.values()) <= 1e-9,
                "MPI restart")
        summary.update(uv_relative_to_zero=compare(uv, zero), fine_relative_to_uv=compare(fine, uv),
                       restart=dict(relative=delta, rows={k: v == resume["rows"][k]
                                                          for k, v in uv["rows"].items()},
                                    source_table=uv["source_table_sha256"] == resume["source_table_sha256"],
                                    whole_checkpoint=uv["checkpoint"] == resume["checkpoint"]))
    else:
        direct, low, high = (raw[name] for name in ("direct", "grid", "gridfine"))
        require(direct["cooling"] is None and low["cooling"] == raw["gridtransfer"]["cooling"]
                and high["cooling"] == raw["finetransfer"]["cooling"]
                and low["cooling"] != high["cooling"] and
                len({v["radiation"] for v in raw.values()}) == 1, "matched tables")
        coarse = compare(low, direct)
        fine = compare(high, direct)
        gates = {k: abs(fine[k]) < .05 and (abs(fine[k]) < abs(coarse[k]) or abs(fine[k]) < .001)
                 for k in ("thermal", "cooled", "heated", "expected") if k in fine}
        if direct["sources"]["expected"] == 0:
            gates["expected"] = low["sources"]["expected"] == high["sources"]["expected"] == 0.
        summary.update(coarse=coarse, fine=fine, gates=gates)
    summary["csv"] = digest("evolution.csv")
    Path("summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False)+"\n")
    print("Verified", digest("summary.json"), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
