#!/usr/bin/env python3
"""Compare the registered moving cloud and gravity-off REANA records."""
import argparse
import json
import math
from pathlib import Path


REGISTRATION = json.loads(Path(__file__).with_name("registration.json").read_text())
PARAMETERS = REGISTRATION["parameters"]
LIMITS = REGISTRATION["limits"]
COUNT = LIMITS["cell_count"]
END = PARAMETERS["free_fall_fraction"] * math.pi / math.sqrt(8)
RADIUS = PARAMETERS["cloud_radius_pc"]
BOLTZMANN = 1.380649e-23
H_MASS = 1.6735575e-27
V_UNIT = math.sqrt(
    6.67430e-11 * PARAMETERS["cloud_mass_solar"] * 1.98847e30
    / (RADIUS * 3.085677581491367e16)
)
C_ISO = math.sqrt(BOLTZMANN * PARAMETERS["temperature_k"]
                  / (PARAMETERS["mean_molecular_weight"] * H_MASS))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse(path, *, allow_midpoint=False):
    case, params, metrics, frames, steps = None, {}, {}, [], []
    for line in path.read_text().splitlines():
        tag, *parts = line.split()
        if tag == "case":
            require(case is None, "Duplicate case")
            case, = parts
        elif tag in ("parameter", "metric"):
            key, *raw = parts
            catalog = params if tag == "parameter" else metrics
            require(key not in catalog, f"Duplicate field {key}")
            catalog[key] = json.loads(" ".join(raw))
        elif tag == "frame":
            number, time, step = parts
            require(int(number) == len(frames), "Missing or out-of-order frame")
            frames.append((float(time), int(step), []))
        elif tag == "cell":
            owner, *raw = parts
            vals = list(map(float, raw))
            require(len(vals) == 14 and all(map(math.isfinite, vals)), f"Invalid cell {owner}")
            cells = frames[-1][2]
            require(int(owner) == len(cells), f"Invalid persistent owner {owner}")
            require(all(x > 0 for x in vals[3:11]), f"Nonpositive gas or geometry for {owner}")
            width, volume, mass, density, pressure, temp = vals[3:6], *vals[6:11]
            require(math.isclose(math.prod(width), volume, rel_tol=1e-12)
                    and math.isclose(density * volume, mass, rel_tol=1e-12),
                    f"Inconsistent cell volume or conservative mass for {owner}")
            expected_temp = (pressure / density) * V_UNIT**2 * PARAMETERS["mean_molecular_weight"] * H_MASS / BOLTZMANN
            require(math.isclose(expected_temp, temp, rel_tol=1e-12), f"Invalid temperature {owner}")
            cells.append(vals)
        elif tag == "step":
            index, *raw = parts
            require(int(index) == len(steps) + 1 and len(raw) == 5, "Invalid step record")
            steps.append(list(map(float, raw)))
        elif tag == "midpoint_metric" and allow_midpoint:
            continue
        else:
            raise ValueError(f"Unknown record {tag}")
    require(params == PARAMETERS, f"{path}: compiled parameters differ from registration")
    require(all(math.isfinite(v) for v in metrics.values()), f"{path}: nonfinite metric")
    return case, metrics, frames, steps


class Gates:
    def __init__(self):
        self.rows = {}

    def add(self, name, actual, relation, limit):
        if relation == ">=":
            passed = actual >= limit
        elif relation == "<=":
            passed = actual <= limit
        else:
            passed = actual == limit
        self.rows[name] = dict(actual=actual, relation=relation, limit=limit, passed=passed)

    def report(self, registration_id=REGISTRATION["id"], **data):
        passed = all(row["passed"] for row in self.rows.values())
        print(json.dumps({"id": registration_id, "passed": passed, **data,
                          "gates": self.rows}, indent=2, allow_nan=False))
        return 0 if passed else 1


def initial_gates(gates, metrics, frames, prefix):
    time, steps, cells = frames[0]
    require(time == 0 and steps == 0, f"{prefix}: initial frame did not start at rest time")
    gates.add(f"{prefix}/start_at_rest", all(c[11:] == [0, 0, 0] for c in cells), "==", True)
    gates.add(f"{prefix}/initial_temperature_error_k",
              max(abs(c[10] - PARAMETERS["temperature_k"]) for c in cells),
              "<=", LIMITS["initial_temperature_error_k_max"])
    cloud_mass = math.fsum(c[7] - PARAMETERS["ambient_density"] * c[6] for c in cells)
    gates.add(f"{prefix}/initial_cloud_mass_error", abs(cloud_mass - 1), "<=",
              LIMITS["initial_cloud_mass_error_max"])
    if prefix != "control":
        gates.add(f"{prefix}/initial_core_inward_acceleration",
                  metrics["initial_core_inward_acceleration"], ">=",
                  LIMITS["initial_core_inward_acceleration_min"])


def frame_gates(gates, frames, prefix):
    gates.add(f"{prefix}/persistent_cell_count",
              all(len(cells) == COUNT for _, _, cells in frames), "==", True)
    box_volume = PARAMETERS["box_length"] ** 3
    error = max(abs(math.fsum(c[6] for c in cells) / box_volume - 1)
                for _, _, cells in frames)
    gates.add(f"{prefix}/snapshots_box_volume", error, "<=", LIMITS["relative_volume_closure_max"])


def evaluate(gates, prefix, record, *, end=END, snapshots=PARAMETERS["snapshots"]):
    case, metrics, frames, steps = record
    require(case == prefix, f"Expected case {prefix}")
    frame_gates(gates, frames, prefix)
    initial_gates(gates, metrics, frames, prefix)
    for name in ("relative_volume_closure", "relative_gcl_error", "relative_mass_error",
                 "relative_momentum_error", "relative_energy_work_error", "relative_kick_work_error"):
        gates.add(f"{prefix}/{name}", metrics[name], "<=", LIMITS[f"{name}_max"])
    gates.add(f"{prefix}/positive_accepted_and_predictor_gas",
              metrics["min_density"] > 0 and metrics["min_pressure"] > 0, "==", True)
    require(len(frames) == snapshots and 0 < len(steps) <= PARAMETERS["maximum_steps"],
            f"{prefix}: incomplete time coverage")
    last_time = 0.
    for time, dt, cfl, cross, gravity in steps:
        require(math.isfinite(time) and math.isfinite(dt) and 0 < dt <= min(cfl, cross, gravity)
                and time > last_time and math.isclose(time, last_time + dt, rel_tol=1e-14)
                and (prefix != "control" or gravity == math.inf), f"{prefix}: invalid adaptive clock")
        last_time = time
    for i, (time, index, _) in enumerate(frames):
        expected = end * i / (len(frames) - 1)
        require(math.isclose(time, expected, abs_tol=1e-14)
                and (index == 0 if i == 0 else index > frames[i - 1][1] and time == steps[index - 1][0]),
                f"{prefix}: frame clock mismatch")
    require(frames[-1][1] == len(steps), f"{prefix}: extra steps beyond the last frame")
    cohort = [i for i, row in enumerate(frames[0][2]) if math.hypot(*row[:3]) < PARAMETERS["core_radius"]]
    return dict(steps=len(steps), metrics=metrics, core_count=len(cohort),
                initial=summarize(frames[0][2], cohort), final=summarize(frames[-1][2], cohort))


def summarize(cells, cohort):
    core = [cells[i] for i in cohort]
    mass = math.fsum(c[7] for c in core)
    radius = [math.hypot(*c[:3]) for c in core]
    inward = -math.fsum(c[7] * math.fsum(x*v for x, v in zip(c[:3], c[11:])) / r
                        for c, r in zip(core, radius) if r > 0) / mass
    return dict(core_mean_volume=math.fsum(c[6] for c in core) / len(core),
                core_mean_density=math.fsum(c[7] * c[8] for c in core) / mass,
                core_inward_speed=inward,
                core_width_min_pc=[min(c[k] for c in core) * RADIUS for k in range(3, 6)],
                core_width_max_pc=[max(c[k] for c in core) * RADIUS for k in range(3, 6)],
                core_temperature_k=[min(c[10] for c in core), max(c[10] for c in core)],
                all_temperature_k=[min(c[10] for c in cells), max(c[10] for c in cells)])


def paired_results(gates, initial, gravity, control, *, end=END, snapshots=PARAMETERS["snapshots"]):
    require(initial[0] == "preflight" and len(initial[2]) == 1 and not initial[3],
            "Expected prerequisite record")
    gates.add("identical_initial_snapshots", gravity[2][0] == control[2][0] == initial[2][0],
              "==", True)
    results = {name: evaluate(gates, name, record, end=end, snapshots=snapshots)
               for name, record in zip(("gravity", "control"), (gravity, control))}
    g, c = results["gravity"], results["control"]
    final, start, off = g["final"], g["initial"], c["final"]
    d, v, s = "core_mean_density", "core_mean_volume", "core_inward_speed"
    for name, actual in (
        ("core_inward_speed", final[s]),
        ("core_inward_speed_gain_over_control", final[s] - off[s]),
        ("core_density_gain_from_initial", final[d] / start[d] - 1),
        ("core_density_gain_over_control", final[d] / off[d] - 1),
        ("core_volume_reduction_from_initial", 1 - final[v] / start[v]),
        ("core_volume_reduction_vs_control", 1 - final[v] / off[v]),
    ):
        gates.add(name, actual, ">=", LIMITS[f"{name}_min"])
    t_unit_kyr = RADIUS * 3.085677581491367e16 / V_UNIT / (365.25 * 86400 * 1000)
    return dict(cases=results, end_code_time=end, end_kyr=end * t_unit_kyr,
                isothermal_sound_speed_km_s=C_ISO / 1000, velocity_unit_km_s=V_UNIT / 1000,
                uniform_sphere_virial=5 * (C_ISO / V_UNIT)**2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("cases", nargs="*", type=Path)
    args = parser.parse_args()
    gates = Gates()
    if args.preflight and not args.cases:
        case, metrics, frames, steps = parse(args.preflight)
        require(case == "preflight" and len(frames) == 1 and not steps, "Expected preflight only")
        frame_gates(gates, frames, case)
        initial_gates(gates, metrics, frames, case)
        gates.add("guard_regression", metrics["hook_guards"], "==", 1)
        return gates.report()
    if len(args.cases) != 2 or not args.preflight:
        parser.error("Provide --preflight PREFLIGHT GRAVITY CONTROL for paired reduction")
    gravity, control = map(parse, args.cases)
    return gates.report(**paired_results(gates, parse(args.preflight), gravity, control))


if __name__ == "__main__":
    raise SystemExit(main())
