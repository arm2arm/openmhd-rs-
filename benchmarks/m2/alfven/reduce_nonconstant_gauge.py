"""Verify the paired prescribed-motion nonconstant gauge controls."""

import argparse
import hashlib
import json
import math
from pathlib import Path


DEFORMING_RESOLUTIONS = (8, 16, 32)
CASES = (("comoving", 8), *(("deforming", n) for n in DEFORMING_RESOLUTIONS))
INTERVALS_PER_PLANE = 4
AMPLITUDE = 1 / 64
GAMMA = 5 / 3
END = 1 / 32
GUIDE = (0.5 / math.sqrt(3),) * 3


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def pin(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def case_name(motion, n, field):
    return f"{motion}-n{n}-{field}"


def case_threads(n):
    return 4 if n == 32 else 2


def read_rows(body, counts):
    rows = {name: [] for name in counts}
    for line in body.decode("ascii").splitlines():
        name, *words = line.split()
        require(name in counts and len(words) == counts[name], "expected typed native record")
        values = tuple(map(float, words))
        require(all(math.isfinite(x) for x in values), "finite native record")
        rows[name].append(values)
    return rows


def verify_snapshot(rows, n):
    require([row[0] for row in rows] == list(range(n**3)), "complete ordered owner inventory")
    require(all(row[1] > 0 and min(row[17:19]) > 0 for row in rows)
            and abs(math.fsum(row[1] for row in rows) - 1) <= 1e-12,
            "positive initial and final cells covering the unit domain")


def read_native(root, motion, n, field):
    folder = root / case_name(motion, n, field)
    record = json.loads((folder / "native.json").read_bytes())
    body = (folder / "stdout.raw").read_bytes()
    steps = INTERVALS_PER_PLANE * n
    require(record["case"] == [motion, n, field] and record["stdout"] == pin(body)
            and record["returncode"] == 0
            and record["args"] == [f"gauge-{field}", motion, str(steps), "0", str(n), str(case_threads(n))],
            "the submitted complete native case")
    rows = read_rows(body, {"INITIAL": 36, "FINAL": 36, "STAGE": 20, "CELL_LEDGER": 8, "GAUGE": 9})
    for name in ("INITIAL", "FINAL"):
        verify_snapshot(rows[name], n)
    stages = rows["STAGE"]
    require([row[:3] for row in stages] ==
            [(i, s, (i + 1)*END/steps) for i in range(steps) for s in range(2)],
            "both Heun stages for each registered time")
    require([row[:2] for row in rows["CELL_LEDGER"]] ==
            [(s, i) for s in range(2) for i in range(n**3)] and len(rows["GAUGE"]) == 1,
            "last-stage owner ledgers and terminal gauge receipt")
    return rows, record


def totals(rows):
    return [math.fsum(row[column] for row in rows) for column in range(5, 10)]


def physical(rows):
    initial, final = (totals(rows[name]) for name in ("INITIAL", "FINAL"))
    stages = rows["STAGE"]
    mass, energy = initial[0], initial[4]
    momentum = math.sqrt(2 * mass * energy)
    gas_budget = max(abs(a - b) / s for a, b, s in
                     zip(initial, final, (mass, momentum, momentum, momentum, energy)))
    mean = max(math.dist(row[11:14], GUIDE) / 0.5 for row in stages)
    gcl = max(abs(row[4]) for row in stages)
    residual = max(row[7] for row in stages)
    minima = [min(min(row[17+k] for name in ("INITIAL", "FINAL") for row in rows[name]),
                  min(row[8+k] for row in stages)) for k in range(2)]
    divergence = {name.lower(): [math.sqrt(math.fsum(row[1]*row[k]**2 for row in rows[name]))
                                  for k in range(33, 36)] for name in ("INITIAL", "FINAL")}
    return dict(gas_budget=gas_budget, stage_mean_error=mean, maximum_gcl=gcl,
                maximum_projection_residual=residual, minimum_density=minima[0], minimum_pressure=minima[1],
                minimum_reported_timestep_limit=min(row[3] for row in stages),
                divergence_rms=divergence, passed=gas_budget <= 1e-10 and mean <= 1e-9 and gcl <= 1e-12
                and all(0 <= row[7] <= 1e-9 for row in stages) and min(minima) > 0)


def amplitude_after_cubic_heun(n):
    sound = math.sqrt(GAMMA)
    phase = math.tau/n
    diagonal = math.sqrt(2)
    # The odd gradient columns of the two-ring quadratic fit are
    # orthogonal by cubic symmetry, so each uses its weighted scalar symbol.
    numerator = 2*math.sin(phase) + (2 + 2*diagonal)*math.sin(2*phase)
    wave_number = math.sqrt(3) * n * numerator / (6 + 4*diagonal)
    radius = (3/(4*math.pi))**(1/3) / n
    damping = 0.15 * sound / radius
    a, phi = AMPLITUDE, 0.0
    steps = INTERVALS_PER_PLANE * n
    dt = END/steps
    for _ in range(steps):
        a_dot = wave_number * phi
        phi_dot = -GAMMA * wave_number * a - damping * phi
        a_star, phi_star = a + dt*a_dot, phi + dt*phi_dot
        a += 0.5*dt*(a_dot + wave_number*phi_star)
        phi += 0.5*dt*(phi_dot - GAMMA*wave_number*a_star - damping*phi_star)
    return a, phi


def magnetic_difference(control, gradient):
    require(all(a[:5] == b[:5] for a, b in zip(control, gradient)),
            "identical prescribed endpoint geometry and owner IDs")
    measured = [(a[1], math.dist(a[14:17], b[14:17])/0.5) for a,b in zip(control, gradient)]
    return dict(relative_B_L1=math.fsum(v*d for v,d in measured), relative_B_max=max(d for _,d in measured))


def refinement(values):
    order = math.log(values[0]/values[2], 4) if min(values) > 0 else None
    return dict(errors=values, order=order, passed=values[0] > values[1] > values[2] and values[2] <= 0.02
                and order is not None and order >= 1.8)


def compare_gauge_frames(control, gradient):
    a, b = control["GAUGE"][0], gradient["GAUGE"][0]
    for row in (a, b):
        require(all(0 <= coordinate < 1 for coordinate in row[3:6])
                and all(turns.is_integer() for turns in row[6:9]),
                "canonical wrapped auxiliary origin and integer winding")
    difference = [math.fsum((y, -x, wy, -wx)) for x, y, wx, wy in zip(a[3:6], b[3:6], a[6:9], b[6:9])]
    return dict(control=dict(constant_offset=a[:3], position=a[3:6], winding=a[6:9]),
                gradient=dict(constant_offset=b[:3], position=b[3:6], winding=b[6:9]),
                constant_offset_equal=a[:3] == b[:3], origin_identical=a[3:9] == b[3:9],
                lifted_origin_difference=difference, lifted_origin_distance=math.hypot(*difference))


def paired(motion, n, control, gradient):
    require(all(a[5:10] == b[5:10] for a, b in zip(control["INITIAL"], gradient["INITIAL"])),
            "identical physical initial gas integrals")
    frame = compare_gauge_frames(control, gradient)
    wave = (1, 1, 1) if motion == "comoving" else (1, 1, 2)
    direction = tuple(k / math.sqrt(sum(x*x for x in wave)) for k in wave)
    phases = [math.tau * math.fsum(k*x for k,x in zip(wave, row[2:5])) for row in control["INITIAL"]]
    initial_gauge = max(
        math.dist(tuple(x-y for x,y in zip(b[10:13], a[10:13])),
                  tuple(AMPLITUDE*k*math.cos(phase) for k in direction)) / AMPLITUDE
        for a,b,phase in zip(control["INITIAL"], gradient["INITIAL"], phases)
    )
    initial_scalar = max(abs(b[13] - a[13]) for a,b in zip(control["INITIAL"], gradient["INITIAL"]))
    require(initial_gauge <= 1e-12 and initial_scalar == 0, "actual pure-gradient injection and zero initial cleaning")
    differences = {name.lower(): magnetic_difference(control[name], gradient[name])
                   for name in ("INITIAL", "FINAL")}
    control_field_error = max(math.dist(row[14:17], GUIDE)/0.5
                              for name in ("INITIAL", "FINAL") for row in control[name])
    require(control_field_error <= 1e-9, "uniform guide-field control")
    details = dict(field_difference=differences, auxiliary_frame=frame, initial_normalized_A_error=initial_gauge,
                   final_phi_amplitude=max(abs(b[13]-a[13]) for a,b in zip(control["FINAL"], gradient["FINAL"])),
                   control_field_error=control_field_error)
    if motion == "comoving":
        a_ref, phi_ref = amplitude_after_cubic_heun(n)
        a_error = max(
            math.dist(tuple(x-y for x,y in zip(b[10:13], a[10:13])),
                      tuple(a_ref*k*math.cos(phase) for k in direction)) / AMPLITUDE
            for a,b,phase in zip(control["FINAL"], gradient["FINAL"], phases)
        )
        phi_error = max(abs(b[13]-a[13]-phi_ref*math.sin(phase))/(AMPLITUDE*math.sqrt(GAMMA))
                        for a,b,phase in zip(control["FINAL"], gradient["FINAL"], phases))
        details["modal_reference"] = dict(a=a_ref, phi=phi_ref, normalized_A_error=a_error,
                                          normalized_phi_error=phi_error)
        details["cubic_passed"] = (max(a_error, phi_error) <= 1e-8 and details["final_phi_amplitude"] > 0
                                   and max(value["relative_B_max"] for value in differences.values()) <= 1e-9)
    return details


def main(root, output):
    entries = {}
    for motion, n in CASES:
        control, control_receipt = read_native(root, motion, n, "control")
        gradient, gradient_receipt = read_native(root, motion, n, "gradient")
        entries[f"{motion}-n{n}"] = dict(control=physical(control), gradient=physical(gradient),
                                        gauge=paired(motion, n, control, gradient),
                                        native=[control_receipt, gradient_receipt])
    ladders = {}
    for label in ("initial", "final"):
        values = [entries[f"deforming-n{n}"]["gauge"]["field_difference"][label]["relative_B_L1"]
                  for n in DEFORMING_RESOLUTIONS]
        ladders[label] = refinement(values)
    physical_passed = all(entry[field]["passed"] for entry in entries.values() for field in ("control", "gradient"))
    frame_passed = all(entry["gauge"]["auxiliary_frame"]["constant_offset_equal"]
                       and entry["gauge"]["auxiliary_frame"]["origin_identical"] for entry in entries.values())
    field_passed = entries["comoving-n8"]["gauge"]["cubic_passed"] and all(
        ladder["passed"] for ladder in ladders.values())
    passed = physical_passed and frame_passed and field_passed
    with output.open("x") as stream:
        json.dump(dict(schema="m2c-nonconstant-gauge-product-frame-diagnostics-v1", cases=entries,
                       intervals_per_plane=INTERVALS_PER_PLANE, ladders=ladders, passed=passed,
                       physical_passed=physical_passed, exact_frame_passed=frame_passed, field_passed=field_passed),
                  stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    raise SystemExit(main(args.cases, args.report))
