
from fractions import Fraction
import gzip
import json
import math
from pathlib import Path
from statistics import median

import numpy as np
from reference import pin, record
from review_athena_refinement import MAGNETIC, restrict, spectrum
from review_c03_fields import ct_endpoint, difference, statistics
from review_initial import require

declared = json.loads(Path("references.json").read_bytes())
common = {n:{} for n in (8,16)}
for label,item in declared.items():
    event,case = item["endpoint"],item["case"]
    zipped = Path(item["file"]).read_bytes()
    require(pin(zipped)==event["compressed_table"],"retained native compressed endpoint")
    raw = gzip.decompress(zipped)
    require(pin(raw)==event["table"],"retained native endpoint bytes")
    grid,facts = ct_endpoint(raw,case["n"],event["time"],event["cycle"])
    require(facts==item["diagnostics"],"native CT positivity and independent divergence match the original")
    for n in common:
        common[n][label]=restrict(grid,n)
    del raw,grid,zipped

def spectral_delta(a,b):
    s,t = (spectrum(grid[...,MAGNETIC]) for grid in (a,b))
    return math.fsum(abs(x-y) for x,y in zip(s["magnetic_energy_by_shell"],t["magnetic_energy_by_shell"]))

output={}
for family in ("blast","vortex"):
    lhs,mid,rhs=(f"{family}{n}" for n in (16,32,64))
    levels = [declared[k]["case"] for k in (lhs,mid,rhs)]
    require(len({c["input"]["sha256"] for c in levels})==len({c["build"]["sha256"] for c in levels})==1
            and len({c["target_time"] for c in levels})==1,"one matched CT profile across space")
    findings = {}
    for n,grids in common.items():
        coarse, fine = difference(grids[lhs],grids[mid]),difference(grids[mid],grids[rhs])
        findings[str(n)] = dict(adjacent_16_to_32=coarse, adjacent_32_to_64=fine,
                                spectral_L1_16_to_32=spectral_delta(grids[lhs],grids[mid]),
                                spectral_L1_32_to_64=spectral_delta(grids[mid],grids[rhs]),
                                finest_statistics=statistics(grids[rhs],levels[0]["fixture"]))
        control=declared.get("vortex64-half-cfl") if family=="vortex" else None
        if control is not None:
            require(control["initial_table"]==declared[rhs]["initial_table"]
                    and control["case"]["build"]==declared[rhs]["case"]["build"]
                    and control["endpoint"]["time"]==declared[rhs]["endpoint"]["time"],
                    "same finest CT initial state and build at the two timesteps")
            findings[str(n)]["cfl_025_to_0125_at_n64"] = difference(grids[rhs],grids["vortex64-half-cfl"])
    output[family]=findings
record(Path("reference-comparison.json"),dict(schema="openmhd-c03-ct-common-grid-uncertainty-study-v1",
       references=declared,common_grids=output,physical_C03=False))
