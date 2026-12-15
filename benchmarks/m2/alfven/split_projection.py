"""Audit one projected split opening and compare all 12 registered raw first steps."""

import argparse
import io
import json
import math
from pathlib import Path
import re

from evolution_inputs import ROUNDED_CHART, sha
from oblique_wave import AMPLITUDE, GUIDE, K, primitive
from review_boost import BOOST_LIMIT, checkpoint_workflow_id
from review_evolution import RawLines, initial_scales
from review_initial import BUDGET_LIMIT, LOCAL_LIMIT, MEAN_LIMIT, maximum, number, require
from review_split_boost_step import PROJECTED, SCHEMA, compare_steps, measure


MODES = {"original": "metric-event-split-resolved-limiters-step", "projected": PROJECTED}
WAVES = ("standing", "travelling")
CATALOG = "f31243c3888da60ca66d3b401da2bedde8a444bd6b4cab7d0c1cdf1068e4ffc3"
ORIGINAL_L1 = 0.6925674753606357
OPERATORS = ("cell_ls", "face_mean", "face_limited")
PROTOCOL = "m2c-split-projection-first-step-v1"


def cube_field(position, parallel):
    """Integrate each Fourier factor separately on the registered opening cubes."""
    require(len(position) == 3 and all(x * 16 in range(1, 16, 2) for x in position),
            "regular opening cube centre")
    phase = math.tau * math.fsum(k*x for k, x in zip(K, position))
    amplitude = math.prod(math.sin(x)/x for x in (math.pi*k/8 for k in K))
    return primitive(amplitude*math.cos(phase), amplitude*math.sin(phase), parallel)["magnetic"]


def matched_trace(raw):
    """Retain the complete common geometry and motion, excluding only the unused CFL estimate."""
    geometry, clock = [], []
    for line in raw.splitlines(keepends=True):
        tag = line.partition(b" ")[0]
        if tag in (b"POLYGON", b"SNAPSHOT", b"END_SNAPSHOT", b"SPLIT_TRANSLATION"):
            geometry.append(line)
        elif tag in (b"CLOCK", b"EVENT_PLAN", b"EVENT_FACE", b"EVENT_LEVEL", b"EVENT_STEP"):
            fields = line.split()
            if tag in (b"CLOCK", b"EVENT_STEP"):
                # The field affects CFL. read_schedule and read_interval checked both
                # occurrences, their cap and the physical interval independently.
                fields[4 if tag == b"CLOCK" else 11] = b"CFL"
            clock.append(b" ".join(fields) + b"\n")
    require(geometry and clock, "geometry and event certificate")
    return dict(geometry=sha(b"".join(geometry)), motion_clock=sha(b"".join(clock)))


def replay(directory, workers, *, modes=MODES):
    raw = (directory / "stdout.raw").read_bytes()
    native = json.loads((directory / "native.json").read_bytes())
    catalog = (directory / "catalog.txt").read_bytes()
    case = native["case"]
    require(sha(catalog) == CATALOG and case["periodic_chart"] == ROUNDED_CHART
            and case["args"][0] in modes.values(), "registered catalogue, chart and split method")
    result = measure(RawLines(io.BytesIO(raw)), native, catalog, workers)
    result.update(matched_trace(raw), workflow=checkpoint_workflow_id(native["workflow"]),
                  native_bytes=len(raw))
    return result


def endpoint(rows, report, parallel, initial, baseline=None):
    """Recompute global diagnostics independently of the snapshot accumulator."""
    words, values, centres = [], [], set()
    for line in rows:
        tag, owner, *fields = line.encode("ascii").split()
        require(tag == b"CELL" and len(fields) == 38, "complete cell trace")
        z = [number(word) for word in fields[3:]]
        require(min(z[6], z[7], z[19], z[20]) > 0, "positive endpoint")
        target = z[26:29]
        if initial:
            centres.add(tuple(z[:3]))
            exact = cube_field(z[:3], parallel)
            require(abs(z[6] * 512 - 1) <= LOCAL_LIMIT and maximum(exact, target) <= LOCAL_LIMIT,
                    "opening cube field and volume")
            target = exact
        # The owner, winding, generator, centroid, volume and the analytic
        # references must agree bit for bit. Match the opening gas and phi too.
        shared = [owner, *fields[:10], *fields[24:35]]
        if initial:
            shared.extend([*fields[10:15], fields[18], fields[22]])
        words.append(b" ".join(shared) + b"\n")
        values.append((z, math.dist(target, z[16:19])))
    require(len(values) == report["cells"] == 512 and (not initial or len(centres) == 512),
            "complete 8 cubed mesh")
    volume = math.fsum(z[6] for z, _ in values)
    require(abs(volume - 1) <= LOCAL_LIMIT, "closed domain")
    gas = [math.fsum(z[i] for z, _ in values) for i in range(7, 12)]
    if baseline is None:
        baseline = gas
    budget = max(abs(a-b)/s for a, b, s in zip(gas, baseline, initial_scales(baseline)))
    mean = [math.fsum(z[6]*z[i] for z, _ in values)/volume for i in range(16, 19)]
    drift = math.dist(mean, GUIDE)/math.hypot(1., AMPLITUDE)
    l1 = math.fsum(z[6]*error for z, error in values)/(volume*AMPLITUDE)
    divergence = {key: math.sqrt(math.fsum(z[6]*z[i]**2 for z, _ in values)/volume)
                  for i, key in enumerate(OPERATORS, 32)}
    require(maximum(mean, report["volume_mean_B"]) <= LOCAL_LIMIT and gas == report["gas"]
            and abs(l1 - report["B_L1_over_amplitude"]) <= LOCAL_LIMIT
            and all(abs(x-report["divergence_rms"][op]) <= LOCAL_LIMIT for op, x in divergence.items()),
            "independently replayed field, gas and raw divergence")
    require(budget <= BUDGET_LIMIT and drift <= MEAN_LIMIT, "gas and harmonic field budgets")
    return dict(common_cells=sha(b"".join(words)), gas=gas, gas_budget=budget, scaled_mean_drift=drift,
                minimum_density=min(z[19] for z, _ in values), minimum_pressure=min(z[20] for z, _ in values),
                B_L1_over_amplitude=l1, divergence_rms=divergence)


def compare_arms(old, new, *, modes=MODES, opening_l1=ORIGINAL_L1):
    first, second = modes
    require(old["case"]["args"][0] == modes[first] and new["case"]["args"][0] == modes[second]
            and old["case"]["args"][1:] == new["case"]["args"][1:]
            and {k: v for k, v in old["case"].items() if k != "args"}
            == {k: v for k, v in new["case"].items() if k != "args"}, "matched method pair")
    require(all(old[k] == new[k] for k in ("geometry", "motion_clock", "first_tick"))
            and old["final"]["time"] == new["final"]["time"] > 0, "matched geometry and clock")
    out = dict(geometry=old["geometry"], motion_clock=old["motion_clock"],
               first_tick=old["first_tick"], time=old["final"]["time"])
    for arm, result in zip(modes, (old, new)):
        require(result["schema"] == SCHEMA and result["physical_steps"] == 1 and result["passed"] is True
                and result["whole_C02"] is False, "reviewed first interval")
        parallel = int(result["case"]["wave"] == "standing")
        opening, accepted = result["boost_endpoints"]
        start = endpoint(opening, result["initial"], parallel, True)
        end = endpoint(accepted, result["final"], parallel, False, start["gas"])
        out[arm] = dict(workflow=result["workflow"], raw_sha256=result["raw_sha256"],
                        native_bytes=result["native_bytes"], initial=start, final=end)
    require(abs(out[first]["initial"]["B_L1_over_amplitude"] - opening_l1) <= LOCAL_LIMIT,
            "baseline W1 field error")
    for key in ("initial", "final"):
        a, b = (out[arm][key] for arm in modes)
        require(a["common_cells"] == b["common_cells"], "identical geometry, references and initial gas")
        require(0 <= b["B_L1_over_amplitude"] < a["B_L1_over_amplitude"], "smaller projected field error")
        out[key + "_change"] = dict(
            fractional_L1_reduction=1-b["B_L1_over_amplitude"]/a["B_L1_over_amplitude"],
            divergence_rms={k: b["divergence_rms"][k]-a["divergence_rms"][k] for k in OPERATORS})
    return out


def reduce_cases(cases, *, modes=MODES, opening_l1=ORIGINAL_L1, protocol=PROTOCOL):
    expected = {(arm, wave, boost) for arm in modes for wave in WAVES for boost in range(3)}
    require(set(cases) == expected, "two methods, both waves, three frames")
    for (arm, wave, boost), r in cases.items():
        case = r["case"]
        require((case["args"][0], case["wave"], case["boost"]) == (modes[arm], wave, boost)
                and case["catalog_sha256"] == CATALOG and case["periodic_chart"] == ROUNDED_CHART,
                "matched registered case")
    require(len({checkpoint_workflow_id(r["workflow"]) for r in cases.values()}) == 12
            and len({r["raw_sha256"] for r in cases.values()}) == 12, "distinct native runs")
    sources = {(r["case"]["source"], r["case"]["binary"]) for r in cases.values()}
    require(len(sources) == 1, "one build for the complete matrix")
    source, binary = sources.pop()
    require(re.fullmatch("[0-9a-f]{40}", source) and re.fullmatch("[0-9a-f]{64}", binary), "build identity")
    pairs, frames = {}, {}
    for wave in WAVES:
        for i in range(3):
            pairs[f"{wave}-{i}"] = compare_arms(*(cases[arm, wave, i] for arm in modes),
                                                   modes=modes, opening_l1=opening_l1)
        for arm in modes:
            for i in (1, 2):
                result = compare_steps(cases[arm, wave, 0], cases[arm, wave, i])
                require(result["passed"] is True, "agreement with the rest-frame endpoints")
                frames[f"{arm}-{wave}-{i}"] = [
                    dict(maximum_geometry=s["maximum_geometry"], maximum_normalized_L1=s["maximum_normalized_L1"],
                         magnetic_L1=s["measures"]["magnetic"]["vector_L1_over_amplitude"])
                    for s in result["snapshots"]]
    return dict(schema=protocol, source=source, binary=binary, catalog=CATALOG, passed=True, whole_C02=False,
                steps_per_case=1, modes=modes, pairs=pairs, boosts=frames, boost_limit=BOOST_LIMIT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("case", "join"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.action == "case":
        result = replay(args.directory, args.workers)
    else:
        result = reduce_cases({
            (arm, wave, i): json.loads((args.directory / f"{arm}-{wave}-{i}.json").read_bytes())
            for arm in MODES for wave in WAVES for i in range(3)})
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
