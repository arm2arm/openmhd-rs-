"""Independently reduce the original localized curl arrays for the paired ladders."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys
from uuid import UUID

import numpy as np


RESOLUTIONS = (8, 16, 32)
MONOMIALS = {"xy": [1, 1, 0], "xyz": [1, 1, 1]}
DIVERGENCES = ("cell_ls", "face_mean", "face_limited")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def load(folder, manifest, label, n, exponents):
    result_path = folder / label / "result.json"
    values_path = folder / label / "observations.npz"
    raw = result_path.read_bytes()
    result = json.loads(raw)
    item = manifest[label]
    require(item["result_sha256"] == sha256(raw).hexdigest()
            and item["observations_sha256"] == result["observations_sha256"]
            and sha256(values_path.read_bytes()).hexdigest() == item["observations_sha256"],
            "actual delivered output words")
    case = result["case"]
    require(result["schema"] == "openmhd.m2c.localized-curl-refinement.v1"
            and case["mesh"] == "seed1" and case["component"] == 2 and case["exponents"] == exponents
            and result["cells"] == n**3 and case["n"] == n and result["passed"],
            "exact expected case and reference or integrity decision")
    with np.load(values_path, allow_pickle=False) as compressed:
        values = {name: compressed[name] for name in compressed.files}
    require(all(x.dtype == np.dtype("<f8") and np.isfinite(x).all() for x in values.values()),
            "finite original binary64 values")
    return result, values


def compare(folder, manifest, monomial, n, operator, support):
    label = f"{monomial}-n{n}-{operator}-{support}"
    reference_label = f"{monomial}-n{n}-reference"
    expected = MONOMIALS[monomial]
    ref, reference = load(folder, manifest, reference_label, n, expected)
    fit, measured = load(folder, manifest, label, n, expected)
    scope = ("mesh", "component", "exponents", "mean", "generator_sha256")
    require(ref["case"]["mode"] == "reference" and fit["case"]["mode"] == "profile"
            and (fit["case"]["operator"], fit["case"]["support"]) == (operator, support)
            and all(fit["case"][key] == ref["case"][key] for key in scope)
            and fit["case"]["reference_workflow"] == manifest[reference_label]["uuid"]
            and fit["case"]["reference_output"] == ref["observations_sha256"]
            and fit["metric_input_sha256"] == ref["metric_input_sha256"] and fit["b_scale"] == ref["b_scale"],
            "reference and fitted profile use identical input words")
    volume = reference["volume"]
    total = np.sum(volume)
    require(volume.shape == (n**3,) and np.all(volume > 0) and abs(total-1) <= 1e-10
            and np.array_equal(volume, measured["volume"]), "full matching actual volume partition")
    field = measured["field"]
    analytic = reference["point" if operator == "point" else "average"]
    require(field.shape == analytic.shape == (len(volume), 3), "physical field dimensions")
    mean = np.array(fit["case"]["mean"])
    fluctuation = field - mean
    error = float(np.average(np.linalg.norm(fluctuation - analytic, axis=1), weights=volume))
    target = float(np.average(np.linalg.norm(analytic, axis=1), weights=volume))
    require(error > 0 and target > 0, "nontrivial localized comparison")
    divergence = measured["divergence"]
    require(divergence.shape == field.shape and measured["arithmetic_face_divergence"].shape == volume.shape
            and ref["reference_uncertainty"] <= 1e-5, "complete physical diagnostics")
    scale = float(fit["b_scale"])
    gap = float(np.max(abs(measured["arithmetic_face_divergence"] - divergence[:, 1])))/scale
    require(gap <= 1e-12, "native face divergence and the independent arithmetic flux")
    mean_error = float(np.max(abs(np.average(fluctuation, axis=0, weights=volume))))/scale
    signed_face_sum = float(abs(np.average(divergence[:, 1], weights=volume)))/scale
    rms = np.sqrt(np.average(divergence**2, axis=0, weights=volume))
    return dict(n=n, workflow=manifest[label]["uuid"], reference=manifest[reference_label]["uuid"],
                physical_l1=error, normalized_l1=error/target,
                reference_uncertainty=ref["reference_uncertainty"], scaled_mean_error=mean_error,
                signed_shared_face_sum=signed_face_sum, rms={k:float(v) for k,v in zip(DIVERGENCES, rms)})


def main(folder, output, selection="registered"):
    supports = {"registered": ("rings", "metric"), "compact": ("compact-metric",),
                "cubic": ("cubic-compact-metric",), "cubic-2p25": ("cubic-2p25-metric",),
                "cubic-64": ("cubic-compact-metric",)}
    require(selection in supports, "registered reduction selection")
    levels = (16, 32, 64) if selection == "cubic-64" else RESOLUTIONS
    profiles = tuple(product(("point", "shared"), supports[selection]))
    folder, output = Path(folder), Path(output)
    manifest = json.loads((folder / "inventory.json").read_bytes())
    all_tags = {f"{monomial}-n{n}-reference" for monomial, n in product(MONOMIALS, levels)}
    all_tags.update(f"{monomial}-n{n}-{operator}-{support}"
                    for monomial, n, (operator, support) in product(MONOMIALS, levels, profiles))
    require(set(manifest) == all_tags and len({UUID(row["uuid"]) for row in manifest.values()}) == len(all_tags),
            "complete independent reference and profile workflow inventory")
    ladders = {}
    for monomial, (operator, support) in product(MONOMIALS, profiles):
        measured = [compare(folder, manifest, monomial, n, operator, support) for n in levels]
        error = [x["physical_l1"] for x in measured]
        slope = float(np.polyfit(-np.log(levels), np.log(error), 1)[0])
        decrease = {k: all(left["rms"][k] > right["rms"][k] for left,right in zip(measured, measured[1:]))
                    for k in DIVERGENCES}
        checks = dict(reference=all(row["reference_uncertainty"] <= 1e-5 for row in measured),
                      order=slope >= 1.8, relative_l1=measured[-1]["normalized_l1"] <= 0.1,
                      shared_face_sum=all(row["signed_shared_face_sum"] <= 1e-12 for row in measured),
                      divergence=all(decrease.values()))
        if operator == "shared":
            checks["mean"] = all(row["scaled_mean_error"] <= 1e-9 for row in measured)
        ladders[f"{monomial}-{operator}-{support}"] = dict(levels=measured, slope=slope,
                                                            decreasing_rms=decrease, checks=checks,
                                                            passed=all(checks.values()))
    report = dict(schema="openmhd.m2c.localized-refinement-reduction.v1", ladders=ladders,
                  ladders_passing=sum(row["passed"] for row in ladders.values()),
                  whole_cf_space=False, inventory_sha256=sha256((folder / "inventory.json").read_bytes()).hexdigest())
    if selection != "registered":
        report["selection"] = selection
    with output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
