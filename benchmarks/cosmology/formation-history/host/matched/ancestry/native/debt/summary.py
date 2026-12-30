"""Cross-check ten measured receipts. Thermal comparisons are descriptive."""
from hashlib import sha256
import json
from math import fsum, log
from pathlib import Path


def require(ok, label):
    if not ok:
        raise ValueError(label)


def load(name, side):
    data = Path(name+".json").read_bytes()
    receipt = json.loads(Path(name+"-receipt.json").read_bytes())
    require(sha256(data).hexdigest() == receipt["output_sha256"]
            and "status 0\n" in receipt["receipt"], "receipt")
    result = json.loads(data)
    require(result["side"] == side, "resolution")
    return result


def compare(side, k, first):
    state = load(f"box-{k}-{side}", side)
    other = load(f"reference-{k}-{side}", side)
    gap = abs(log(other["a"]/state["a"]))
    require(other["index"] == state["index"] == k and gap <= .005, "reference clock")
    gas = state["regions"]
    energy = state["energy"]
    box = state["sums"]
    sums = gas["sums"]
    reset = first["sums"]
    # Independent regrouping keeps each species and the signed inventory separate.
    initial = fsum(reset[q] for q in ["heat", "kinetic_gas", "kinetic_dark", "work", "released"])
    final = fsum((sums["heat"], sums["positive"], -sums["negative"], box["kinetic_gas"],
                  box["kinetic_dark"], box["released"]))
    residual = (final-initial)/box["kinetic"]
    require(abs(residual-energy["signed_open_over_k"]) < 1e-10, "independent energy sum")
    subset = gas["selections"]
    bulk = subset["cool_diffuse"]
    concentrated = gas["octant"][gas["peak_octant"]]
    near = subset["reference_near"]
    ref_diffuse = fsum(other["phase"][j]["mass"] for j in (0, 1, 3, 4))
    # Phase index = 3*density_bin + temperature_bin.
    for field in ("heat", "mass", "volume", "negative", "positive"):
        if bulk[field] is not None:
            total = fsum(gas["phase"][j][field] for j in (0, 1, 3, 4))
            require(abs(bulk[field]-total) <= 1e-10, "phase closure")
    require(sums["negative"] > 0, "registered states have negative total work")
    t, b = [item["thermal"]["mean_ionized"] for item in (gas, other)]
    return dict(side=side, index=k, a=state["a"], log_gap=gap, first_log_step=energy["first_logged_step"],
                energy_open_over_k=residual, judge_open_over_k=energy["judge_open_over_k"],
                dropping_work_over_k=energy["dropping_work_over_k"],
                signed_work_over_k=energy["signed_work_over_k"], signed_work_over_u=gas["signed_over_heat"],
                absolute_work_over_u=gas["absolute_over_heat"], negative=sums["negative"],
                positive=sums["positive"], heat=sums["heat"], entropy=box["entropy"],
                entropy_below_90_percent_mass=gas["thermal"]["low_entropy_mass"],
                maximum_partition_error=gas["partition_residual"],
                nonpositive_shown=subset["nonpositive_shown"],
                negative_cells_mass=subset["negative_cells"]["mass"],
                negative_in_underdense=subset["underdense"]["negative"],
                negative_in_hot=subset["hot"]["negative"], negative_in_dense=subset["dense"]["negative"],
                under_1e4_K_and_below_ten_times_mean=bulk, reference_bulk_mass=ref_diffuse,
                bulk_majority=bulk["negative"] > .5, largest_octant_negative=concentrated["negative"],
                octant_majority=concentrated["negative"] > .5, top_one_percent=gas["tail_mass_one_percent"],
                reference_near=near, ionized_mean_k=[t, b], relative_reference_mean=b/t-1,
                temperature_warning=abs(b/t-1) > .1, passes=energy["passes"])


def report():
    rows = []
    for side in (32, 64):
        first = load(f"initial-{side}", side)
        require(first["a"] == 1/64, "opening clock")
        for k in (0, 1):
            rows.append(compare(side, k, first))
    return dict(cases=rows, early_screen=all(r["passes"] for r in rows),
                fine_temperature_warning=any(r["temperature_warning"] for r in rows if r["side"] == 64))


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, allow_nan=False))
