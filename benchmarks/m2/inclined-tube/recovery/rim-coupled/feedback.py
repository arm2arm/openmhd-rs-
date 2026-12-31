"""Compare the coupled gas and field against the paired, no-feedback windows."""
from hashlib import sha256
import json
import math
from pathlib import Path
import re

RULES = ("drift", "local", "rim")
TICKS = (11, 12, 13)
INPUTS = {
    "solver": "c3e82d97df3662a28f873b52516125530e7675c1a8d6f19175ae7f2a1e9ef7c0",
    "frames.py": "610e602d9ca665e788b3dacd2569dc58b492def8dc15aa0b5288c8f0b493910c",
    "states.py": "a2bbf91347a7b9e1f76c57807709cb5aef9987b9d1bb19a87852dd1d5794e760",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verified(filename, digest):
    data = Path(filename).read_bytes()
    require(sha256(data).hexdigest() == digest, filename)
    return json.loads(data)


def entries(log, key):
    return [s.split() for s in re.findall(r"^"+key+r" (.*)$", log, re.M)]


def stages(log, rule, n, grid):
    checks = entries(log, "CHECK")
    fluxes = entries(log, "FLUX")
    regions = entries(log, "RIM")
    require(len(checks) == len(fluxes) == 2*len(regions) == 4*(n//16), "stage count")
    result = []
    for i, (check, flux) in enumerate(zip(checks, fluxes)):
        step = 11*(n//16)+i//2
        expected = grid["timings"][str(step)]["counts"]
        require(list(map(int, regions[i//2][:4])) == expected, "face inventory")
        active = dict(drift=0, local=6*n**3, rim=expected[2])[rule]
        selected, changed, fraction, digest = flux
        require(int(selected) == active and 0 <= int(changed) <= active and
                0 < float(fraction) <= 1 and re.fullmatch("[0-9a-f]{64}", digest), "flux")
        values = list(map(float, check))
        error, mean, density, pressure, solve, *budget = values
        require(len(values) == 10 and all(map(math.isfinite, values)) and
                0 <= error <= 1e-11 and 0 <= mean <= 1e-9 and 0 <= solve <= 1e-9 and
                min(density, pressure) > 0 and max(map(abs, budget)) <= 1e-10, "stage budgets")
        result.append(dict(exchange=error, mean=mean, density=density, pressure=pressure,
                           solve=solve, budget=budget, cfl=float(fraction), changed=int(changed),
                           selected=active, face_digest=digest))
    return result


def observe(job, grid, ref, origin, rule):
    n = ref["n"]
    data = job["progress"]
    source = ref["rows"][1]["digest"]
    command = f"PAIR_N={n} PAIR_RULE={rule} PAIR_ORIGIN={origin} "
    require(job["inputs"] == dict(INPUTS, **{"input.bin": source}) and
            job["args"][-1].startswith(command) and "INPUT "+source in data and
            "1 passed; 0 failed" in data and "status 0" in job["receipt"] and
            sha256(data.encode()).hexdigest() == job["output_sha256"], "job identity")
    archive, = re.findall(r"^([0-9a-f]{64})  coupled.bin.xz$", data, re.M)
    line, = re.findall(r"^COUPLED (.*)$", data, re.M)
    frames = json.loads(line)
    rows = frames["rows"]
    require(frames["n"] == n and frames["initial_b2"] == grid["frames"]["initial_b2"]
            and [r["step"] for r in rows] == [r["step"] for r in ref["rows"]]
            and rows[0]["digest"] == ref["rows"][0]["digest"]
            and rows[1]["gas"] == ref["rows"][1]["gas"], "frame inventory")
    [value], = entries(data, "START")
    pressure_shift = float(value)
    require(math.isfinite(pressure_shift) and pressure_shift >= 0, "initial pressure")
    if rule == "drift":
        require(pressure_shift == 0 and [r["full"] for r in rows] ==
                [r["full"] for r in ref["rows"]], "Drift trajectory changed")
    else:
        require(rows[1]["magnetic"] == ref["rows"][1]["magnetic"], "initial Local field")
    endpoints = entries(data, "ENDPOINT")
    require([int(step) for step, value in endpoints] == [r["step"] for r in rows[1:]], "clock")
    for row, (_, value) in zip(rows[1:], endpoints):
        field = row["field"]
        field["translation"] = float(value)
        require(0 <= row["pressure_error"] <= 1e-12 and
                max(map(abs, row["budget"])) <= 1e-10 and
                0 <= field["mean_over_scale"] <= 1e-9 and len(field["divergence_rms"]) == 3 and
                all(x >= 0 and math.isfinite(x) for x in [field["energy"], field["axial"],
                    field["translation"], *field["divergence_rms"]]), "saved state")
    return dict(archive=archive, pressure_shift=pressure_shift,
                stages=stages(data, rule, n, grid), frames=rows[1:])


def effects(a, b):
    return dict(energy_loss=b["energy"]-a["energy"], translation=a["translation"]-b["translation"],
                divergence=[x-y for x, y in zip(a["divergence_rms"], b["divergence_rms"])],
                axial=a["axial"]-b["axial"])


def compare():
    references = verified("references.json",
        "ab5382f0bb0e869a3071cc5d4e4bf2bde15671393c326692d2a7acc47d728135")
    past = verified("prior.json",
        "381f1cfaf99952f70173a70b74e79ac1d8e23302701e5bf9eda0c1060eca8af1")
    archive = verified("origins.json",
        "f19ae2a4f4fc81bdc15d74d9848318b7200489a0abeaa809e233c0bb58e6121b")
    jobs = json.loads(Path("measurements.json").read_bytes())
    require(len(jobs) == len({j["name"] for j in jobs.values()}) == 6, "six separate jobs")
    grids = {}
    for ref, grid in zip(references, past["grids"]):
        n = ref["n"]
        require(n == grid["n"], "grid")
        position, = re.findall(r"^ORIGIN .* (\[[^\n]+\])$", archive[f"n{n}"]["progress"], re.M)
        origin = position.strip("[]").replace(" ", "")
        trials = {r: observe(jobs[r+str(n)], grid, ref, origin, r) for r in RULES}
        require(trials["rim"]["frames"][0] == trials["local"]["frames"][0]
                and trials["rim"]["pressure_shift"] == trials["local"]["pressure_shift"],
                "different initial states")
        windows = {}
        for j in TICKS:
            current = {name: trial["frames"][(j-11)*n//16] for name, trial in trials.items()}
            previous = grid["snapshots"][str(j*n//16)]
            fields = {name: row["field"] for name, row in current.items()}
            differences = {name: effects(fields[name], previous[name]) for name in RULES}
            gap = effects(fields["rim"], fields["local"])
            windows[j] = dict(metrics=fields, rim_minus_local=gap, feedback=differences,
                                larger_loss=gap["energy_loss"] > 0, larger_translation=gap["translation"] > 0,
                                larger_divergence=[x > 0 for x in gap["divergence"]],
                                gas_changed=current["rim"]["gas"] != current["local"]["gas"])
        grids[n] = dict(trials=trials, windows=windows)
    series = {}
    for name in RULES:
        values = [grids[32]["windows"][j]["metrics"][name]["axial"] -
                  grids[16]["windows"][j]["metrics"][name]["axial"] for j in TICKS]
        feedback = [v-past["series"][str(j)][name]["axial"] for v, j in zip(values, TICKS)]
        changes = [y-x for x, y in zip(values, values[1:])]
        series[name] = dict(axial=values, changes=changes, feedback=feedback,
                            positive_endpoints=all(v > 0 for v in values[1:]),
                            positive_changes=all(v > 0 for v in changes))
    return dict(grids=grids, series=series)


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True, indent=2, allow_nan=False))
