"""Cross-check published measurements for #104, #105 and the six C03 recoveries.

Success means the archived results (including failures) agree with the
original criteria. This is a review of reductions, not a new simulation.
"""
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
WAVES = ROOT / "benchmarks/m4/mhd_local_steps/evidence"
DRIFT = ROOT / "tests/reference/m2_c03_recovery/bdeda42e1f"
FREEZE = "benchmarks/m2/c03/freeze_v1.json"
FREEZE_SHA = "9f39fc1d5c6feaaa4d70553b8cf847058976fbd7079389fc56c56525203d8771"
FAMILIES = {
    f"{wave}-{n}-{frame}" for wave, n, frame in itertools.product(
        ("standing", "travelling"), (8, 16), ("fixed", "rigid"))
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def read(path, digest=None):
    raw = path.read_bytes()
    if digest:
        require(hashlib.sha256(raw).hexdigest() == digest, f"changed archive {path.name}")
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def magnetic(norms):
    require(norms.keys() == {"density", "pressure", "velocity", "magnetic"}
            and all(0 <= v <= 0.005 for v in norms.values()), "wave field limits")
    return norms["magnetic"]


def ladder(initial, quarter):
    return quarter <= initial or max(initial, quarter) <= 1e-7


def accepted(case):
    ends = case["interval_ends"]
    require([events[-1] for events in case["event_grid"]] == ends, "terminal clock")
    times = [struct.unpack(">d", bytes.fromhex(word))[0] for word in ends]
    widths = [b - a for a, b in zip([0.0] + times, times)]
    require(times[-1] == 1/8 and min(widths) > 0, "accepted macro intervals")
    rms = math.sqrt(math.fsum(h**3 for h in widths) / math.fsum(widths))
    require(math.isclose(rms, case["steps"]["time_weighted_rms"], rel_tol=1e-12),
            "accepted RMS width")
    return times, rms


def original(rev, archive, short):
    failures = set()
    changes = {}
    require(archive["comparisons"].keys() == {"wave-" + k for k in FAMILIES}, rev)
    for name, result in sorted(archive["comparisons"].items()):
        require(short["comparisons"][name] == result, name + " comparison")
        rows, mixed, errors = [], 0, []
        for level in ("global", "0", "1", "2"):
            key = name + "-" + level
            row, receipt = archive["cases"][key], short["records"][key]
            require(row["source"].startswith(rev)
                    and row["stdout"] == receipt["runs"]["evolution"]["stdout"], key)
            if level == "global":
                continue
            abandoned = sum(e["posts"] for trial in row["abandoned_trials"] for e in trial)
            traced = receipt["reduced"]["mixed_faces"]
            require(row["mixed_face_posts"] + abandoned == traced, key + " mixed posts")
            mixed += traced
            rows.append(row)
            errors.append(magnetic(result[level]["norms"]))
        first, half, last = rows
        (t, h), _, (u, k) = map(accepted, rows)
        passed = mixed > 0 and ladder(errors[0], errors[2])
        recorded = result["ladder"]
        require((recorded["coarse"], recorded["fine"], recorded["mixed_faces"], recorded["passed"])
                == (errors[0], errors[2], mixed, passed), name + " verdict")
        if not passed:
            failures.add(name)
        if rev == "9770fd00" and not passed:
            require(first["event_grid"] == half["event_grid"]
                    and first["event_grid"][0] == last["event_grid"][0]
                    and len(t) == len(u), name + " matched clocks")
            p, q = (row["first_interval_mixed_face_posts"] for row in (first, last))
            require(p != q, name + " first mixed posts")
            changes[name] = abs(k/h-1)*1e6
            print(f"  {name}  B {errors[0]:.5g} -> {errors[2]:.5g}  posts {p} -> {q}"
                  f"  RMS change {(k/h-1)*1e6:+.3f} ppm  max sync offset "
                  f"{max(abs(a-b) for a, b in zip(t, u)):.3g}")
    require(len(failures) == 5, rev + " historical verdicts")
    print(f"#104 {rev}  3/8 cap ladders passed, failures " + ", ".join(sorted(failures)))
    if changes:
        worst = max(changes, key=changes.get)
        print(f"  Largest RMS width change {changes[worst]:.3f} ppm in {worst}")
    return failures


def matched_clocks(failures, archived, controls):
    remaining = set()
    for name in sorted(failures):
        family = name.removeprefix("wave-")
        comparisons = controls["comparisons"][family]
        initial = archived["cases"][name + "-0"]["interval_ends"]
        common = [f"macro-{family}-{i}" for i in ("0", "2")]
        for key in common:
            row = controls["records"][key]
            require(row["passed"] and row["interval_ends"] == initial, key + " common clock")
        a, b = [magnetic(comparisons[k]["original"]) for k in common]
        require(not ladder(a, b), family + " common-clock reversal")
        for ref in ("fine_4096", "fine_8192"):
            coarse, fine = [magnetic(comparisons[name + "-" + i][ref]) for i in ("0", "2")]
            if not ladder(coarse, fine):
                remaining.add((ref, family))
    expected = {"standing-8-fixed", "standing-8-rigid", "travelling-8-rigid"}
    require(remaining == set(itertools.product(("fine_4096", "fine_8192"), expected)),
            "fine-reference reversals")
    print("#104 common clock  5/5 reversals, both finer references retain " +
          ", ".join(sorted(expected)))


def prescribed(data):
    require(data["families"].keys() == FAMILIES and len(data["records"]) == 32,
            "prescribed families")
    ratios = []
    for family, result in sorted(data["families"].items()):
        half = int(family.split("-")[1])**3 // 2
        for level, count in zip(("global", "0", "1", "2"), (8192, 256, 512, 1024)):
            record = data["records"][f"wave-{family}-{level}"]
            clock = record["clock"]
            steps = clock["observed_clocks"]["steps"]
            local = level != "global"
            require(record["stage"]["passed"] and clock["observed_intervals"] == count
                    and clock["observed_events"] == count * (4 if local else 1)
                    and steps["minimum"] == steps["maximum"] == clock["width"] == 0.125/count
                    and clock["off_grid"] == clock["wrong_bins"] == clock["rejected_trials"] == 0,
                    family + " prescribed grid")
            if local:
                require(clock["observed_populations"] == [
                    dict(bins=[half, half, 0, 0], intervals=count)]
                    and clock["observed_clocks"]["mixed_face_posts"] > 0, family + " bins")
        a, b, c = (magnetic(result["norms"][i]) for i in "012")
        require(a > b > c > 0 and ladder(a, c) and result["passed"], family + " refinement")
        ratios.append(a/c)
    print(f"#104 prescribed  8/8 passed, B error reduction {min(ratios):.2f}–{max(ratios):.2f}x")


def compare_fields(errors, limits, label):
    require(errors.keys() == limits.keys() and len(errors) == 12, label + " field set")
    require(all(math.isfinite(x) and x >= 0 for x in errors.values()), label + " invalid L1")
    return {k: errors[k] <= limit for k, limit in limits.items()}


def original_vortex(frame, gate):
    old = read(WAVES / f"newton-scale-9770fd00-{frame}.json")
    require(old["criteria_sha256"][FREEZE] == FREEZE_SHA and old["motion"] == frame
            and old["n"] == 64, frame + " original vortex")
    limits = dict(gate["field_limits"], spectrum=gate["magnetic_spectrum_limit"])
    for name in ("local", "global_", "endpoint"):
        data = old["endpoint"] if name == "endpoint" else old["ct"][name]
        require(data.keys() == limits.keys(), name + " CT fields")
        for field, limit in limits.items():
            value = data[field]["value"]
            require(data[field]["limit"] == limit and math.isfinite(value) and value >= 0
                    and (value <= limit) == data[field]["passed"] == (name == "endpoint"),
                    f"{frame} {name} {field}")
    print(f"#105 9770fd00 {frame}  local vs global 13/13, each vs CT128 0/13")


def spectrum_error(grid):
    a, b = [grid[k]["resolved_spectrum"]["magnetic_energy_by_shell"]
            for k in ("voronoi", "ct_n128")]
    require(len(a) == len(b) == 15 and all(0 <= x < math.inf for x in a + b), "spectrum bins")
    return math.fsum(abs(x-y) for x, y in zip(a, b))


def endpoint(name, row, gate, div_limit, binary):
    case, m = row["case"], row["measurement"]
    origin, accuracy = m["origin"], m["reference_accuracy"]
    require(case["matrix"] == name and case["binary_sha256"] == binary
            and case["flag"] == "--cartesian-drift-hlld-v1"
            and case["motion"] == ("fixed" if name.endswith("-fixed") else "rigid-rest")
            and case["n"] == gate["candidate_n"] == 64
            and case["end"] == origin["time"] == gate["time"]
            and case["fixture"] == origin["fixture"]
            and origin["comparison_n"] == gate["comparison_n"] == 16
            and origin["ct_levels"] == [32, 64, 128], name + " scope")
    errors = m["voronoi_to_finest_ct_l1"]
    comparisons = [("fields", errors, gate["field_limits"])]
    if "central_inversion_limits" in gate:
        comparisons.append(("blast_inversion", accuracy["blast_inversion"]["errors"],
                            gate["central_inversion_limits"]))
    for field, values, limits in comparisons:
        checks = compare_fields(values, limits, name)
        require(accuracy[field] == dict(errors=values, limits=limits, checks=checks)
                and all(checks.values()), name + " " + field)
    error = spectrum_error(m["common_grid"])
    limit = gate["magnetic_spectrum_limit"]
    saved = accuracy["spectrum"]
    require(math.isclose(error, saved["error"], rel_tol=1e-13)
            and error <= limit == saved["limit"] and saved["passed"], name + " spectrum")
    div = row["physical"]["endpoint"]["dimensionless_divergence_rms"]["face_limited"]
    require(0 <= div <= div_limit and row["physical"]["passed"] and row["passed"],
            name + " physical review")
    print(f"Drift global {name}  13/13, B L1 {errors['magnetic_vector']:.6g}, "
          f"spectrum {error:.6g}/{limit:.6g}, limited-face RMS {div:.6g}")


def recovery():
    limits = read(ROOT / FREEZE, FREEZE_SHA)["limits"]
    for frame in ("fixed", "rigid-rest"):
        original_vortex(frame, limits["accuracy"]["periodic-orszag-tang-v1"])
    outcome = read(DRIFT / "outcome.json")
    pins = outcome["evidence_sha256"]
    diagnostics = read(DRIFT / "diagnostics.json.gz", pins["diagnostics.json.gz"])
    require(diagnostics["build"] == outcome["build"]
            and outcome["build"]["source"].startswith("bdeda42e1f"), "Drift source")
    for frame in ("fixed", "rigid-rest"):
        key = "sphere-" + frame
        row = diagnostics["ladders"][key]
        coarse, middle, fine = row["errors"]
        require(all(0 < lo <= hi for lo, hi in (coarse, middle, fine)), key + " error intervals")
        lower = math.log2(coarse[0]/fine[1])/2
        require(lower >= 1.8 and math.isclose(lower, row["order_interval"][0], rel_tol=1e-12)
                and row["passed"] and outcome["six"][key], key + " sphere order")
        print(f"Drift {key}  lower order {lower:.6f} >= 1.8")
    for problem, fixture in (("blast", "periodic-blast-v1"), ("vortex", "periodic-orszag-tang-v1")):
        for chart in ("fixed", "rigid"):
            key = f"{problem}-n64-{chart}"
            path = DRIFT / (key + ".json.gz")
            row = read(path, pins[path.name])
            require(row["case"]["fixture"] == fixture and outcome["six"][key]
                    and row["uuid"] == outcome["endpoints"][key]["workflow"], key + " receipt")
            endpoint(key, row, limits["accuracy"][fixture], limits["divergence"]["limits"][fixture],
                     outcome["build"]["binary_sha256"])


def main():
    clocks = read(WAVES / "issue-104-clocks.json.gz")
    for rev in ("08a8b196", "9770fd00"):
        archive = clocks["archived"][rev]
        failures = original(rev, archive, read(WAVES / f"reana-short-{rev}.json"))
        if rev == "9770fd00":
            matched_clocks(failures, archive, clocks["reana"])
    prescribed(read(WAVES / "issue-104-newton.json"))
    recovery()
    print("Archived measurements agree. Historical failures remain failures.")


if __name__ == "__main__":
    main()
