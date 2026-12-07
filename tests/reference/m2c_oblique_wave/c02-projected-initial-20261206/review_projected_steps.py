"""Verify the bounded C02 pilot against the retained initial magnetic means."""

import argparse
import gzip
import json
import math
from pathlib import Path

from diagnose_harmonic import dot, fit, transverse
from evolution_inputs import COMPACT_PROJECTED_INITIAL, require
from evolution_segments import invocation
from oblique_wave import AMPLITUDE, END, GUIDE
from review_evolution import RawLines, header, read_stage, snapshot_header
from review_initial import BUDGET_LIMIT, MEAN_LIMIT, number
from stitch_residual_segments import check_checkpoint, receipt


def rate_row(vol, field, reference):
    centered = [a-b for a,b in zip(field, GUIDE)]
    expected = [a-b for a,b in zip(reference, GUIDE)]
    return vol, transverse(centered), transverse(expected), dot(centered, GUIDE)


def review(directory, previous_rates):
    native = json.loads((directory / "result.json").read_bytes())
    case = native["case"]
    require(case["face_reconstruction"] == COMPACT_PROJECTED_INITIAL and case["wave"] == "standing"
            and case["n"] == 16 and native["returncode"] == 0 and native["timed_out"] is False
            and native["invocation"] == invocation(case, dict(steps=2, seconds=case["seconds"], previous=None)),
            "exact completed projected initialization probe")
    marker = receipt((directory / "stderr.txt").read_bytes())
    check_checkpoint(directory / "checkpoint.bin", marker)
    require((marker["first"], marker["last"], marker["finished"], marker["parent"]) == (0, 2, False, "-"),
            "two actual accepted steps and closed checkpoint")
    earlier = {}
    for row in previous_rates.splitlines():
        if row.startswith(b"RATE_CELL "):
            words = row.split()
            require(len(words) == 24 and words[1] not in earlier, "complete original initial identities")
            earlier[words[1]] = words[2:12]
    require(len(earlier) == 4096, "original 16-cubed measured cells")

    before_errors, after_errors, volumes = [], [], []
    before_mode, after_mode = [], []
    gas_terms = [[], [], [], [], []]
    with gzip.open(directory / "stdout.gz", "rb") as file:
        stream = RawLines(file)
        scales = header(stream.line(), case, 1)
        faces = snapshot_header(stream.line(), 0, len(earlier), 0.)
        polys = 0
        line = stream.line()
        while line.startswith(b"CELL "):
            row = line.split()
            require(len(row) == 40 and row[2:5] == [b"0"]*3 and row[1] in earlier, "same initial cell")
            exact = earlier.pop(row[1])
            initial = row[5:]
            require([initial[6], *initial[:3], *initial[26:29]] == [*exact[:4], *exact[7:10]]
                    and initial[7:12] == initial[21:26] and number(initial[15]) == 0.,
                    "same geometry, analytic cell field, gas integrals and zero cleaning field")
            volume = number(initial[6])
            stored = list(map(number, exact[4:7]))
            projected = list(map(number, initial[16:19]))
            analytic = list(map(number, exact[7:10]))
            volumes.append(volume)
            before_errors.append(volume * math.dist(stored, analytic))
            after_errors.append(volume * math.dist(projected, analytic))
            before_mode.append(rate_row(volume, stored, analytic))
            after_mode.append(rate_row(volume, projected, analytic))
            for bucket, value in zip(gas_terms, initial[7:12]):
                bucket.append(number(value))
            line = stream.line()
            while line.startswith(b"POLYGON "):
                require(line.split(maxsplit=2)[1] == row[1], "snapshot polygon owner")
                polys += 1
                line = stream.line()
        require(not earlier and polys == 2*faces and line.split() == [b"END_SNAPSHOT", b"0"],
                "closed initial snapshot")
        initial_gas = [math.fsum(term) for term in gas_terms]
        cap = END / case["cap_count"]
        time, budget, mean, gcl, solve = 0., 0., 0., 0., 0.
        min_pressure = math.inf
        for step in (1, 2):
            stages = [read_stage(stream.line().split(),step,label,time,cap,END)
                      for label in (b"predictor", b"corrector")]
            require(stages[0][:4] == stages[1][:4], "matched Heun stage clock")
            for values in stages:
                budget = max(budget, *(abs(a-b)/s for a,b,s in zip(values[9:14],initial_gas,scales)))
                mean = max(mean, math.dist(values[14:17],GUIDE)/math.sqrt(1+AMPLITUDE**2))
                gcl = max(gcl, values[6])
                solve = max(solve, values[5])
                min_pressure = min(min_pressure,values[8])
            require(stream.line().split() == [b"FACE_RECONSTRUCTION",str(step).encode(),b"0",b"0"],
                    "no face reconstruction fallback in the bounded probe")
            time = stages[-1][1]
        require(time == marker["time"] and not stream.line(), "complete accepted clock and trace")
        stream.finish(native)
    require(budget <= BUDGET_LIMIT and mean <= MEAN_LIMIT and gcl <= 1e-12
            and solve <= 1e-9 and min_pressure > 0., "accepted stage budgets, mean field, geometry and pressure")
    norm = math.fsum(volumes) * AMPLITUDE
    return dict(job=native["slurm_job"], motion=case["motion"], cells=len(volumes), stage_count=4,
                initial_B_L1_sampled=math.fsum(before_errors)/norm,
                initial_B_L1_projected=math.fsum(after_errors)/norm,
                sampled_mode=fit(before_mode), projected_mode=fit(after_mode),
                gas_budget=budget, mean_drift=mean, gcl=gcl, solve_residual=solve,
                minimum_pressure=min_pressure, final_time=time, checkpoint=marker["digest"],
                source=case["source"], proposed_executable=case["binary"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("previous_rates", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.directory,args.previous_rates.read_bytes()), indent=2, sort_keys=True, allow_nan=False))
