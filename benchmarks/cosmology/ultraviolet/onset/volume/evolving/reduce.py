"""Recheck the seed-17 comparisons using the archived per-workflow reports."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def need(ok, what):
    if not ok:
        raise ValueError(what)


def digest(name):
    return sha256(Path(name).read_bytes()).hexdigest()


def read(name):
    return json.loads(Path(name).read_bytes())


def change(value, baseline):
    return (value-baseline)/baseline if baseline else None


def reduce():
    jobs = read("receipts.json")
    reference = read("reference.json")
    rules = ("fixed", "ionized", "atomic")
    labels = [f"box-{field}-{n}-{rule}" for field in ("zero", "fine")
              for n in (27, 54) for rule in rules]
    controls = ["control-"+s for s in ("fixed", "ionized", "atomic", "resume")]
    need(set(jobs["cases"]) == set(labels+controls), "matrix")
    histories, volumes, pressures = {}, {}, {}
    inputs = {k: digest(k) for k in ("reduce.py", "receipts.json", "reference.json")}
    for label in labels+controls:
        path = label+".json"
        inputs[path] = digest(path)
        receipt = jobs["cases"][label]
        need(inputs[path] == receipt["report"] and receipt["workflow"]["status"] == "finished"
             and receipt["cpu"] == 8 and receipt["memory"] == "24Gi", "workflow")
        doc = read(path)
        plan, out, p = doc["parent"], doc["volume"], doc["pressure"]
        small = label in controls
        if small:
            policy = "atomic" if label.endswith("resume") else label.split("-")[1]
            field, steps = ("zero" if policy == "ionized" else "fine"), 27
        else:
            _, field, n, policy = label.split("-")
            steps = int(n)
        case = ("low-" if small else "")+field
        key = f"pair-{case}-{steps}-17"
        ref = reference[key]
        times = ref["plan"]["pair"]["epochs"]
        need(doc["passed"] and doc["inputs"]["build.json"] == jobs["mpi"]["report"]
             and doc["inputs"]["solver.gz"] == jobs["mpi"]["solver"]["gz"] and
             plan["reference"] == key and plan["case"] == case and plan["rule"] == policy
             and plan["resume"] == (label == "control-resume") and ref["passed"]
             and plan["sha256"] == ref["plan"]["parent.bin"]["sha256"]
             and plan["pair"] == dict(epochs=times, seed=17), "matched inputs")
        need(out["steps"] == out["adaptive_updates"] == len(times) == steps and
             out["gas_cells"] == out["dark_particles"] == (32 if small else 64)**3 and
             out["ranks"] == 8 and out["a"] == times[-1] == .205, "endpoints")
        need(max(out["baryon_error"], out["rates"]["max_relative_baryon_error"],
                 out["source_energy_residual"]) <= 1e-9 and
             (field == "fine" or out["sources"]["heated"] == 0), "ledger")
        if policy == "fixed":
            need(not p and all(out[k] == ref["volume"][k] for k in
                               ("threshold_kg_m3", "source_table_sha256", "rows")), "fixed")
        else:
            need([r["a"] for r in p] == times and
                 all(abs(r["hydrogen_cm3"]/r["reference"]-1) == r["error"] <= 1e-8
                     for r in p), "pressure")
        histories[label], volumes[label] = p, out
        pressures[label] = dict(first=p[0]["hydrogen_cm3"], last=p[-1]["hydrogen_cm3"]) if p else None
    need(volumes["control-resume"] == volumes["control-atomic"] and
         histories["control-resume"] == histories["control-atomic"], "rank restart")
    rows = {}
    for label in labels+controls:
        v = volumes[label]
        rows[label] = dict(gross_msun=v["sources"]["formed"]*1e10/.678, stars=v["stars"],
                           dense=v["dense_cells"], gas_fraction=v["gas_fraction"],
                           thermal=v["thermal"], sink_mass=v["bh"], pressure=pressures[label])
    for name in labels:
        row = rows[name]
        for kind, other in [("vs_fixed", name.rsplit("-", 1)[0]+"-fixed"),
                            ("vs_27", name.replace("-54-", "-27-")),
                            ("vs_zero", name.replace("-fine-", "-zero-"))]:
            row[kind] = {k: change(row[k], rows[other][k]) for k in ("gross_msun", "thermal")}
    return dict(passed=True, inputs=inputs, cases=rows, matched_restart=True,
                pressure_epochs=sum(map(len, histories.values())),
                peak_pressure_error=max(r["error"] for p in histories.values() for r in p),
                peak_baryon_error=max(max(v["baryon_error"], v["rates"]["max_relative_baryon_error"])
                                       for v in volumes.values()),
                peak_source_error=max(v["source_energy_residual"] for v in volumes.values()))


if __name__ == "__main__":
    need(sys.platform == "linux", "run on REANA")
    Path("result.json").write_text(json.dumps(reduce(), sort_keys=True, indent=2, allow_nan=False)+"\n")
    print("Verified", digest("result.json"))
