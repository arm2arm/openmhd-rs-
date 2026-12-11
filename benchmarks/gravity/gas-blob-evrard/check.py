#!/usr/bin/env python3
"""Evaluate frozen geometry, budgets and radial diagnostics on archived states."""
import hashlib
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REG = json.loads((HERE / "registration.json").read_text())
G = REG["geometry"]
M = REG["model"]
S = REG["stepping"]
D = REG["long_diagnostics"]
BUDGET = ("mass_error", "source_adjusted_momentum_error", "net_momentum_error",
          "energy_minus_work_error", "kick_work_error", "volume_closure", "gcl_error",
          "density", "pressure", "temperature", "work", "changed_faces", "event_steps",
          "smooth_steps")


def read(path):
    case = parameters = final = None
    frames = []
    topology = []
    budget = None
    lines = path.read_text().splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines.pop()
    for line in lines:
        tag, *words = line.split()
        if tag == "case":
            assert words[0] == REG["id"]
            case = words[1]
        elif tag == "parameters":
            parameters = list(map(float, words))
        elif tag == "team":
            assert int(words[0]) > 0
        elif tag == "budget":
            if len(words) != len(BUDGET):
                raise ValueError("Wrong number of budget fields")
            budget = dict(zip(BUDGET, map(float, words)))
        elif tag == "frame":
            i, t, n, faces, oblique, non_six = words
            frames.append(dict(index=int(i), time=float(t), macros=int(n), faces=int(faces),
                               oblique=int(oblique), non_six=int(non_six), cells=[], budget=budget))
        elif tag == "cell":
            # A bounded run may be terminated in the middle of one stdout row.
            if len(words) != 19:
                break
            i, ix, iy, iz, incidences, *data = words
            x, y, z, cx, cy, cz, volume, mass, rho, p, kelvin, vx, vy, vz = map(float, data)
            frames[-1]["cells"].append(dict(id=int(i), winding=list(map(int, (ix, iy, iz))),
                incidences=int(incidences), site=(x, y, z), centroid=(cx, cy, cz),
                volume=volume, mass=mass, density=rho, pressure=p, kelvin=kelvin, v=(vx, vy, vz)))
        elif tag == "topology":
            t, deleted, added = words
            topology.append((float(t), int(deleted), int(added)))
        elif tag == "complete":
            n, t, seconds = words
            final = dict(macros=int(n), time=float(t), seconds=float(seconds))
        else:
            raise ValueError(f"Unknown record: {tag}")
    return case, parameters, [f for f in frames if len(f["cells"]) == G["count"]], topology, final


def wrap(x):
    return x - G["box"] * round(x / G["box"])


def radial(cell):
    x = [wrap(a-b) for a, b in zip(cell["centroid"], G["center"])]
    r = math.hypot(*x)
    return r, sum(a*b for a, b in zip(x, cell["v"])) / r if r else 0.


def radial_stats(rows):
    if not rows:
        return None
    mass = sum(c["mass"] for c in rows)
    volume = sum(c["volume"] for c in rows)
    density = mass / volume
    pressure = sum(c["volume"] * c["pressure"] for c in rows) / volume
    return dict(count=len(rows), mass=mass, volume=volume, density=density, pressure=pressure,
                radial_velocity=sum(c["mass"] * radial(c)[1] for c in rows) / mass,
                entropy=sum(c["mass"] * c["pressure"] / c["density"]**M["gamma"] for c in rows) / mass,
                temperature=sum(c["mass"] * c["kelvin"] for c in rows) / mass,
                sound_speed=math.sqrt(M["gamma"] * pressure / density))


def diagnostics(frames):
    dr = D["radial_shell_width"]
    shell_count = math.ceil(math.sqrt(3) * G["box"] / (2 * dr))
    summaries = []
    for frame in frames:
        shells = [[] for _ in range(shell_count)]
        for c in frame["cells"]:
            r, _ = radial(c)
            shells[min(int(r/dr), len(shells)-1)].append(c)
        cells = frame["cells"]
        stats = [radial_stats(shell) for shell in shells]
        summaries.append(dict(time=frame["time"], shells=stats,
            central=radial_stats([c for c in cells if radial(c)[0] < D["central_radius"]]),
            infall=radial_stats([c for c in cells if D["central_radius"] <= radial(c)[0] < 1.]),
            kinetic=sum(c["mass"] * math.hypot(*c["v"])**2 / 2 for c in cells),
            thermal=sum(c["mass"] * M["u0"] * c["kelvin"] / M["temperature_K"] for c in cells),
            max_temperature=max(c["kelvin"] for c in cells)))
    initial = summaries[0]["central"]
    infall = next((f for f in summaries if f["infall"] and
                   f["infall"]["radial_velocity"] <= -D["infall_speed_threshold"]), None)
    bounce = next((f for f in summaries if infall and f["time"] > infall["time"] and f["central"]
                   and f["central"]["radial_velocity"] >= D["bounce_radial_speed_threshold"]
                   and f["central"]["temperature"] >= M["temperature_K"]*D["bounce_min_temperature_ratio"]), None)
    shock_candidates = []
    shock = None
    for f in summaries:
        if not bounce or f["time"] < bounce["time"]:
            continue
        for i, (inner, outer) in enumerate(zip(f["shells"], f["shells"][1:])):
            radius = (i+1)*dr
            if (radius < D["central_radius"] or not inner or not outer
                    or inner["density"] < D["shock_min_density_ratio"] * outer["density"]
                    or inner["pressure"] < D["shock_min_pressure_ratio"] * outer["pressure"]
                    or inner["entropy"] < D["shock_min_entropy_ratio"] * outer["entropy"]):
                continue
            candidate = dict(time=f["time"], radius=radius, inner=inner, outer=outer)
            if not shock:
                for prior in shock_candidates:
                    dt, distance = f["time"]-prior["time"], radius-prior["radius"]
                    if dt < D["shock_min_time_span"] or distance < D["shock_min_radius_displacement"] - 1e-14:
                        continue
                    speed = distance / dt
                    mach = [(speed - row["outer"]["radial_velocity"]) / row["outer"]["sound_speed"]
                            for row in (prior, candidate)]
                    # Require an intervening candidate with the same or a larger radius
                    # than the first, no farther out than the last candidate.
                    intermediate = any(prior["time"] < row["time"] < f["time"]
                                       and prior["radius"] <= row["radius"] <= radius
                                       for row in shock_candidates)
                    if min(mach) >= D["shock_min_relative_mach"] and intermediate:
                        shock = dict(first=prior, last=candidate, shock_speed=speed, relative_mach=mach)
                        break
            shock_candidates.append(candidate)
    reference = next((f for f in summaries if math.isclose(f["time"], D["profile_time"])), None)
    return dict(shell_width=dr, summaries=summaries, reference_profile=reference,
                initial_central=initial, infall_time=None if infall is None else infall["time"],
                bounce_time=None if bounce is None else bounce["time"],
                shock_candidate_count=len(shock_candidates), outward_shock_candidate=shock)


def evaluate(path):
    case, params, frames, topology, final = read(path)
    scientific_case = {"pilot-indexed-six-hour": "pilot", "long-indexed-six-hour": "long"}.get(case, case)
    expected = [G["count"], G["box"], M["gamma"], M["u0"], M["temperature_K"],
        M["ambient_density"], M["core_cap_radius"], M["quadrature_per_axis"], M["pm_side"],
        *[S[name] for name in ("max_dt", "cfl_fraction", "drift_fraction", "gravity_fraction",
                                "output_interval", "pilot_frames", "long_frames", "event_level")]]
    count = {"initial": 0, "pilot": S["pilot_frames"], "long": S["long_frames"]}.get(scientific_case)
    limits = REG["gates"]
    gates = dict(parameters=params == expected,
                 completed=bool(count is not None and final and len(frames) == count + 1
                                and final["time"] == count*S["output_interval"]))
    verdict = dict(case=case, gates=gates, passed=False, complete=final,
                   stdout_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    if not frames:
        return verdict
    first, last = frames[0], frames[-1]
    expected_sites = [tuple(map(float, line.split())) for line in (HERE / "sites.txt").read_text().splitlines()]
    gates["frozen_sites"] = [c["site"] for c in first["cells"]] == expected_sites
    gates["snapshots"] = all(f["index"] == i and f["time"] == i*S["output_interval"] for i, f in enumerate(frames))
    gates["persistent_geometry"] = all(
        [c["id"] for c in f["cells"]] == list(range(G["count"]))
        and sum(c["incidences"] for c in f["cells"]) == 2*f["faces"]
        and f["oblique"]/f["faces"] >= G["minimum_oblique_fraction"]
        and f["non_six"] >= G["minimum_non_six_cells"]
        and all(c["volume"] > 0 and all(0 <= v < G["box"] for v in c["site"]) for c in f["cells"])
        for f in frames)
    gates["initial_rest"] = all(c["v"] == (0., 0., 0.) for c in first["cells"])
    gates["initial_temperature"] = all(abs(c["kelvin"] - M["temperature_K"]) <= limits["initial_temperature_abs_error_K"]
                                       for c in first["cells"])
    gates["initial_mass"] = abs(sum(c["mass"] for c in first["cells"]) - M["cloud_mass"] - M["ambient_mass"]) <= limits["mass_error"]
    gates["finite_and_positive"] = all(
        math.isfinite(f["budget"][metric]) and f["budget"][metric] > 0
        and all(math.isfinite(c[field]) and c[field] > 0 for c in f["cells"])
        for f in frames for metric, field in
        (("density", "density"), ("pressure", "pressure"), ("temperature", "kelvin")))
    for metric in BUDGET[:7]:
        gates[metric] = all(0 <= f["budget"][metric] <= limits[metric] for f in frames)
    result = diagnostics(frames)
    drift = max(math.hypot(*(wrap(x-y) for x, y in zip(a["site"], b["site"])))
                for a, b in zip(last["cells"], first["cells"]))
    changed = sum(a+b for t, a, b in topology if t <= last["time"])
    if count:
        gates["verified_topology_change"] = (last["budget"]["event_steps"] > 0
            and changed == last["budget"]["changed_faces"] and changed >= G["minimum_changed_face_keys"])
        gates["moving_generators"] = drift >= G["minimum_max_generator_drift"]
        gates["observed_infall"] = any(f["infall"] and f["infall"]["radial_velocity"] <= -limits["minimum_pilot_infall_speed"]
                                      for f in result["summaries"])
        gates["central_heating"] = any(f["central"] and f["central"]["temperature"] >=
                                       M["temperature_K"]*(1+limits["minimum_pilot_central_heating_fraction"])
                                       for f in result["summaries"])
    if scientific_case == "long":
        gates["profile_t0p8"] = result["reference_profile"] is not None
        gates["detected_bounce"] = result["bounce_time"] is not None
        gates["outward_shock_candidate"] = result["outward_shock_candidate"] is not None
    verdict.update(passed=all(gates.values()), archive_end_time=last["time"],
                   archived_frames=len(frames), max_generator_drift=drift, last_budget=last["budget"],
                   topology_changes=topology, radial=result)
    return verdict


if __name__ == "__main__":
    result = evaluate(Path(sys.argv[1]))
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(0 if result["passed"] else 1)
