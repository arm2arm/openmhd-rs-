#!/usr/bin/env python3
"""Verify the bounded preflight and compare all three griddings at fixed softening."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from check import compare


HERE = Path(__file__).resolve().parent
GRIDS = (16, 32, 64)
SOFTENINGS = ("0.1", "0.05", "0.025")


def key(n, eps):
    return f"sphere-{n}-{round(1000*float(eps)):03d}"


def review(directory):
    raw = (directory/"provenance.json").read_bytes()
    meta = json.loads(raw)
    binary = meta["binaries"]["collapse-initial"]
    names = {key(n, e) for n in GRIDS for e in SOFTENINGS}
    if ({k for k, v in meta["runs"].items() if "timeout" in v["args"]} != names
            or {p.stem for p in directory.glob("sphere-*.txt")} != names
            or meta["profile"] != "release" or meta["codegen_units"] != 16 or meta["lto"] != "off"):
        raise ValueError("unexpected sphere inventory or build")
    cases, refinement = {}, {}
    for eps in SOFTENINGS:
        for n in GRIDS:
            name = key(n, eps)
            job = meta["runs"][name]
            body = (directory/(name+".txt")).read_bytes()
            removed = job["trailing_lfs_removed"]
            if not (job["args"] == ["timeout", "900", "./solver", str(n), eps]
                    and job["inputs"] == {"solver": binary} and job["return_code"] == 0
                    and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi"
                    and job["resources"][:2] == ["x86_64", "1"] and job["resources"][-1] == "2147483648"
                    and removed in (0, 1) and sha256(body).hexdigest() == job["archived_sha256"]
                    and sha256(body+b"\n"*removed).hexdigest() == job["output_sha256"]):
                raise ValueError(name+" receipt")
            cases[name] = compare(body.decode("ascii"), n, float(eps))
        pairs = (cases[key(n, eps)] for n in (16, 64))
        coarse, fine = pairs
        refinement[eps] = {k: fine[k] < coarse[k] for k in
                           ("max_mass_error", "max_relative_acceleration_error")}
    passed = all(c["passed"] for c in cases.values()) and all(all(v.values()) for v in refinement.values())
    return dict(binary=binary, revision=meta["revision"], receipt_sha256=sha256(raw).hexdigest(),
                cases=cases, refinement=refinement, passed=passed)


if __name__ == "__main__":
    result = review(HERE/"rows")
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    sys.exit(0 if result["passed"] else 1)
