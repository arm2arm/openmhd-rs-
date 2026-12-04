"""Compare a curl's divergence diagnostics with the analytic-field diagnostics."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from uuid import UUID

import numpy as np


OPERATORS = ("cell_ls", "face_mean", "face_limited")
EXPONENTS = {"xy": [1, 1, 0], "xyz": [1, 1, 1]}
SAMPLING = {"point": "point", "shared": "average"}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def rms(values, volume):
    return np.sqrt(np.average(values**2, axis=0, weights=volume))


def paired(fitted, analytic, volume, field_scale):
    n = len(volume)
    require(volume.shape == (n,) and n > 0 and np.isfinite(volume).all() and np.all(volume > 0)
            and abs(float(np.sum(volume))-1) < 1e-10, "valid relative volume partition")
    require(fitted.shape == analytic.shape == (n, 3) and np.isfinite(fitted).all() and np.isfinite(analytic).all()
            and np.isfinite(field_scale) and field_scale > 0, "valid matched divergence arrays and scale")
    delta = fitted - analytic
    scaled = delta * (np.cbrt(volume)/field_scale)[:, None]
    return {operator: dict(fitted=float(x), analytic=float(y), delta=float(z), scaled_delta=float(w))
            for operator,x,y,z,w in zip(OPERATORS,rms(fitted,volume),rms(analytic,volume),
                                       rms(delta,volume),rms(scaled,volume))}


def observation(root, label, pin):
    results = (root/label/"result.json").read_bytes()
    packed = root/label/"observations.npz"
    result = json.loads(results)
    require(sha256(results).hexdigest() == pin["result_sha256"]
            and sha256(packed.read_bytes()).hexdigest() == pin["arrays_sha256"]
            and result["observations_sha256" if label == "profile" else "arrays_sha256"] == pin["arrays_sha256"]
            and str(UUID(pin["workflow"])) == pin["workflow"], "original result and array identities")
    return result, packed


def level(root, row, family, operator):
    n = row["n"]
    fit, measured = observation(root, "profile", row["profile"])
    truth, reference = observation(root, "analytic", row["analytic"])
    case = fit["case"]
    exact_case = truth["case"]["reference_case"]
    require(fit["schema"] == "openmhd.m2c.localized-curl-refinement.v1" and fit["passed"] is True
            and truth["schema"] == "openmhd.m2c.localized-divergence-response.v1"
            and case["mode"] == "profile" and case["support"] == "cubic-compact-metric"
            and case["operator"] == operator and truth["case"]["sampling"] == SAMPLING[operator]
            and case["n"] == exact_case["n"] == n and fit["cells"] == truth["cells"] == n**3
            and case["exponents"] == exact_case["exponents"] == EXPONENTS[family]
            and case["mesh"] == exact_case["mesh"] == "seed1" and case["component"] == exact_case["component"] == 2
            and case["mean"] == exact_case["mean"] and case["generator_sha256"] == exact_case["generator_sha256"]
            and case["reference_workflow"] == truth["case"]["reference_workflow"]
            and case["reference_output"] == truth["case"]["inputs"]["reference.npz"]
            and fit["metric_input_sha256"] == truth["case"]["metric_input_sha256"], "same exact sampling and mesh")
    with np.load(measured, allow_pickle=False) as fit_fields, np.load(reference, allow_pickle=False) as analytic_fields:
        volume = fit_fields["volume"]
        require(np.array_equal(volume, analytic_fields["volume"]), "original volume words")
        values = paired(fit_fields["divergence"], analytic_fields["analytic"], volume, fit["b_scale"])
    for key, metrics in values.items():
        require(abs(metrics["fitted"] - fit["divergence"][key]["rms"]) <= 2e-14
                and abs(metrics["analytic"] - truth["observations"][key]["analytic"]["rms"]) <= 2e-14,
                "reproduced original separate RMS")
    return dict(n=n, model=row["profile"]["workflow"], analytic=row["analytic"]["workflow"],
                analytic_sensitivity=truth["sensitivity_passed"], metrics=values)


def main(folder, output):
    directory = Path(folder)
    manifest = json.loads((directory/"question.json").read_bytes())
    family, operator = manifest["family"],manifest["operator"]
    require(family in EXPONENTS and operator in SAMPLING, "registered family and sampling")
    inventory = manifest["levels"]
    require([row["n"] for row in inventory] in ([8,16,32],[8,16,32,64]),
            "registered matched levels")
    levels = [level(directory/str(row["n"]),row,family,operator) for row in inventory]
    result = dict(schema="openmhd.m2c.localized-divergence-residuals.v1", observations=levels,
                  question=manifest, whole_cf_space=False)
    with Path(output).open("x") as stream:
        json.dump(result,stream,indent=2,allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
