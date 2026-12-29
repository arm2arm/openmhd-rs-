"""Audit one full crossing of the N=32 rectangular inclined flux tube."""

import argparse
import csv
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
import sys
import zlib


HERE = Path(__file__).resolve().parent
SHORT = HERE.parent
TUBE = SHORT.parent
MOTIONS = ("fixed", "comoving", "boost")
FRAMES = (0, 64, 128, 512, 1024, 1536, 2048)
TIMES = (1/16, 1/4, 1/2, 3/4, 1.)
PANELS = {"B2": "energy_over_initial", "Bz": "mean_abs_axial_over_initial_rms"}
PINS = {
    "check.py": "6d97aad6110c9a8860c0d8b3767823fd24c02f113bc9232e0d21b2656127c741",
    "rectangular/rectangular.py": "30743ce849c4076a36170890c20bc6189aaf534079c50fe39442a4f520259c6a",
    "rectangular/rows/provenance.json": "3132aa2c2005378af96fee99bc398dc37e41bb27c03a1ad3eda79ed3a12d7fd3",
    "rectangular/through-32.json": "2933819153e696b05a8dee94000af39a1e9723f600232290689d20d2936eaba5",
    "crossing/provenance.json": "23640f8f213e82e446ffb9dd8eaee6268242e275507b6ffbf4f58cb7e1720644",
    "crossing/summary.json": "9aa06fa97d5a53af7e50063f40d02d26d3d14b29ec7208bca8383c58e67079b5",
    "figure-15/readings.csv": "5b57f964b6b3d7b2e8aeb1d3828b919640145ae91304a7b011d20979f41fe328",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def receipt(motion, run, binary):
    group = "fct27f"
    expected = ["timeout", "28800", "./solver", "rectangular-crossing", motion, "32", "4"]
    require(motion in MOTIONS and run["args"] == expected and run["inputs"] == {"solver": binary}
            and run["cpu"] == run["threads"] == 4 and run["memory"] == "12Gi"
            and run["group"] == group and run["return_code"] == 0
            and re.fullmatch(rf"om26-{group}-{motion}-32\.[1-9][0-9]*", run["name"])
            and all(re.fullmatch("[0-9a-f]{64}", run[k]) for k in ("command_sha256", "image_sha256")),
            "wrong solver invocation " + motion)
    arch, cores, _, memory = run["resources"]
    require(arch == "x86_64" and int(cores) > 0 and memory == "12884901888", "observed resources")


def successful_rust_test(log, method):
    """Rust --nocapture inserts the two strip measurements before its verdict."""
    lines = log.strip().splitlines()
    if (len(lines) < 4 or lines[0] != "running 1 test" or lines[-2] != ""
            or not lines[-1].startswith("test result: ok. 1 passed; 0 failed; 0 ignored;")):
        return False
    header = "test "+method+" ... "
    if method != "moving3::projection::strips::rectangular_strip_restart_and_screen_scale":
        return lines[1:-2] == [header+"ok"]
    if len(lines) != 6 or not lines[1].startswith(header) or lines[3] != "ok":
        return False
    strip = lines[1][len(header):].split()
    screen = lines[2].split()
    if (strip[:3] != ["STRIP", "16", "4"] or len(strip) != 9
            or screen[:4] != ["SCREEN", "16", "4", "4"] or len(screen) != 9):
        return False
    try:
        return all(math.isfinite(float(x)) for x in strip[3:]+screen[4:])
    except ValueError:
        return False


def controls(directory, manifest):
    """Bind the required independent tests, their input bytes and actual success lines."""
    project = "moving3::projection::"
    methods = {
        "fct27q": ["Full.test_"+key for key in ("prefix", "prefix_measurements", "cadence",
                                               "common_times", "strokes", "receipt", "scoped_status",
                                               "rust_diagnostics")],
        "fct27e": ["tests::"+key for key in (
            "full_rectangular_output_times", "full_rectangular_crossing_inputs",
            "registered_rectangular_inputs", "tube_checks_compiled_geometry_capacity",
            "tube_periods_axis_and_return", "tube_curl_has_azimuthal_orientation")]
        + ["faces::tests::isolated_methods_and_endpoints", "faces::tests::periodic_jump_counts_and_thresholds"],
        "fct27t": [project+key for key in (
            "spectral::rectangular::unequal_lengths_match_an_impulse_and_invert",
            "spectral::rectangular::rectangular_plan_checks_coordinates_and_volume",
            "spectral::rectangular::rectangular_screen_matches_iterative_shuffled_owners",
            "tests::periodic_screen_matches_cg_on_shuffled_owners",
            "tests::periodic_screen_rejects_mismatched_sparse_rows",
            "strips::rectangular_strip_restart_and_screen_scale")],
        "fct27w": [project+"spectral::rectangular::rectangular_tiles_match_one_and_four_threads"],
    }
    files = {f: sha256((HERE/f).read_bytes()).hexdigest() for f in ("full.py", "test_full.py")}
    runs = manifest["runs"]
    expected = set()
    for group, tests in methods.items():
        python = group == "fct27q"
        cpu = 4 if group == "fct27w" else 1
        gib = 1 if python else 2
        for method in tests:
            key = method[len("Full.test_"):] if python else method.split("::")[-1]
            expected.add(key)
            run = runs[key]
            body = (directory/(key+".txt")).read_bytes()
            removed = run["trailing_lfs_removed"]
            require(type(removed) is int and removed in (0, 1, 2)
                    and sha256(body).hexdigest() == run["archived_sha256"]
                    and sha256(body+b"\n"*removed).hexdigest() == run["output_sha256"],
                    "damaged control " + key)
            log = body.decode("utf-8")
            if python:
                args = ["python3", "-B", "test_full.py", method, "-v"]
                inputs = files
                valid = method in log and "Ran 1 test in " in log and log.rstrip().endswith("\nOK")
            else:
                args = ["./solver", method, "--exact", "--nocapture"]
                binary = "inclined-tube-tests" if group == "fct27e" else "mhd_vector_pot"
                inputs = {"solver": manifest["binaries"][binary]}
                valid = (re.fullmatch("[0-9a-f]{64}", inputs["solver"])
                         and successful_rust_test(log, method))
            arch, cores, _, memory = run["resources"]
            require(valid and run["group"] == group and run["args"] == args and run["inputs"] == inputs
                    and run["return_code"] == 0 and run["cpu"] == run["threads"] == cpu
                    and run["memory"] == f"{gib}Gi" and memory == str(gib*2**30)
                    and arch == "x86_64" and int(cores) > 0
                    and re.fullmatch(rf"om26-{group}-{key.replace('_', '-')}\.[1-9][0-9]*", run["name"])
                    and all(re.fullmatch("[0-9a-f]{64}", run[k]) for k in ("command_sha256", "image_sha256")),
                    "invalid preflight " + key)
    require({k for k, v in runs.items() if v["group"] != "fct27f"} == expected,
            "unexpected preflight inventory")
    return {k: len(v) for k, v in methods.items()}


class Prefix:
    """Compare every ASCII line, including spaces, numeric spellings and LF framing."""

    def __init__(self, new, old):
        self.new = new
        self.old = old
        self.digest = sha256()
        self.size = 0

    def readline(self):
        line = self.new.readline()
        require(line.endswith("\n") and line == self.old.readline(), "changed native short prefix")
        body = line.encode("ascii")
        self.digest.update(body)
        self.size += len(body)
        return line

    def finish(self):
        require(self.size and self.old.readline() == "END 128\n" and not self.old.read(),
                "unexpected short trailer")
        return dict(sha256=self.digest.hexdigest(), bytes=self.size, steps=128, frames=3)


def samples(history):
    require(tuple(row["step"] for row in history) == FRAMES
            and all(row["time"] == row["step"]/2048 for row in history), "wrong full frame cadence")
    return {row["time"]: row for row in history}


def paper(history, text):
    measured = samples(history)
    reader = csv.DictReader(io.StringIO(text))
    require(reader.fieldnames == "panel mesh N t estimate lower_stroke upper_stroke".split(),
            "unexpected Figure 15 columns")
    found = {}
    for row in reader:
        if row["mesh"] != "fixed" or row["N"] != "32":
            continue
        panel, time = row["panel"], float(row["t"])
        key = panel, time
        low, center, high = (float(row[k]) for k in ("lower_stroke", "estimate", "upper_stroke"))
        require(panel in PANELS and time in TIMES and key not in found
                and all(map(math.isfinite, (low, center, high))) and 0 <= low <= center <= high,
                "changed Figure 15 selection or stroke")
        value = measured[time][PANELS[panel]]
        require(math.isfinite(value), "invalid measured ordinate")
        found[key] = dict(time=time, measured=value, estimate=center, lower_stroke=low,
                          upper_stroke=high, measured_minus_estimate=value-center,
                          inside_stroke=low <= value <= high)
    require(len(found) == 2*len(TIMES), "incomplete Figure 15 selection")
    return {panel: [found[panel, t] for t in TIMES] for panel in PANELS}


def resolution(fine, coarse):
    """Signed N32 minus N16 changes. The additional N32 t=1/32 sample has no peer."""
    current = samples(fine["history"])
    old = coarse["history"]
    require(len(old) == 17 and all(row["step"] == 64*i and row["time"] == i/16
                                   for i, row in enumerate(old)), "incomplete N16 history")
    reference = {row["time"]: row for row in old}
    require(sorted(reference.keys() & current.keys()) == [0., *TIMES], "wrong common times")
    history = []
    for time in (0., *TIMES):
        a, b = reference[time], current[time]
        row = dict(time=time, step16=a["step"], step32=b["step"])
        for k in (*PANELS.values(), "budget", "mean_over_scale"):
            row[k] = b[k] - a[k]
        for k, count in (("divergence_rms", 3), ("conserved", 5)):
            require(len(a[k]) == len(b[k]) == count, "missing components " + k)
            row[k] = [y-x for x, y in zip(a[k], b[k])]
        history.append(row)
    result = {k: fine[k] - coarse[k] for k in
              ("initial_energy_over_continuum", "initial_mean_b2", "translated_initial_vector_l1_over_scale")}
    return dict(result, history=history)


def prefix_result(result, previous, identity):
    # Every numeric field in the short report, including both S and F reductions.
    expected = dict(result, **{key: identity[key] for key in ("output_sha256", "archived_sha256")},
                    workflow=identity["name"])
    require(expected == previous, "short numeric comparison changed")


def read_case(r, stream, short, motion, seed, old_case, old_run):
    g = r.FINE
    for source, steps in ((stream, 2048), (short, 128)):
        dt, = g.record(source, ["INCLINED_RECTANGULAR_V1", motion, "32", str(steps)], 1)
        require(dt == g.DT == 1/2048, "wrong rectangular step size")
    prefix = Prefix(stream, short)
    stages, solves, history = [], [], []
    for step in range(2049):
        source = prefix if step <= 128 else stream
        if step:
            for stage in range(2):
                stages.append(g.record(source, ["S", str(step), str(stage)], 5))
                solves.append(r.fourier(source, step, stage))
        if step not in FRAMES:
            continue
        rows = g.frame(source, motion, step)
        if step == 0:
            require(r.seed_equal(rows, seed), "initial positions, potential or field differ from N32 seed")
            first = rows
            initial = g.totals(first)
            b2 = math.fsum(b*b for q in first for b in q[12:15])/g.COUNT
            continuum = g.FIELD**2*math.pi*0.3**2*math.sqrt(5)/2
        history.append(dict(**g.measures(rows, initial, step), **g.magnetic(rows, b2)))
        if step == 128:
            identity = prefix.finish()
            short_l1 = math.fsum(math.dist(q[12:15], first[r.previous(g, i, motion)][12:15])
                                 for i, q in enumerate(rows))/(g.COUNT*g.FIELD)
            short_result = dict(initial_mean_b2=b2, initial_energy_over_continuum=b2/continuum,
                                history=history, translated_initial_vector_l1_over_scale=short_l1,
                                stages=r.stage_summary(stages, solves), failed=[])
            prefix_result(short_result, old_case, old_run)
    g.record(stream, ["END", "2048"], 0)
    require(not stream.read(), "trailing full output")
    samples(history)
    stages = r.stage_summary(stages, solves)
    failed = list(stages["failed"])
    if max(row["budget"] for row in history) > 1e-10:
        failed.append("budget")
    if max(row["mean_over_scale"] for row in history) > 1e-9:
        failed.append("sampled mean")
    # At t=1 the relative shift is (32,32,64) cells, or zero for comoving.
    translated = math.fsum(math.dist(q[12:15], old[12:15]) for q, old in zip(rows, first))/(g.COUNT*g.FIELD)
    return dict(history=history, stages=stages, initial_mean_b2=b2, initial_energy_over_continuum=b2/continuum,
                translated_initial_vector_l1_over_scale=translated, prefix=identity, failed=failed), rows


def reference16(r, runs, report, motion):
    run = runs[motion]
    path = TUBE/"crossing"/(motion + ".txt.gz")
    with r.packet(path.read_bytes(), run) as reader:
        result, _, _ = r.COARSE.read_case(reader, motion, crossing=True)
    require(dict(result, sha256=run["archived_sha256"]) == report["cases"][motion],
            "changed N16 crossing " + motion)
    return result


def outcome(cases, motion, boost):
    full = motion is None
    expected = MOTIONS if full else (motion,)
    require(set(cases) == {m+"-32" for m in expected} and (boost is not None) == full,
            "incomplete crossing inventory")
    failed = {key: list(row["failed"]) for key, row in cases.items() if row["failed"]}
    if full and boost["magnetic_l1_over_scale"] > 1e-3:
        failed.setdefault("boost-32", []).append("boost magnetic field")
    return dict(complete=full, passed=not failed if full else None, failed=failed,
                case_passed=None if full else not failed)


def review(directory, motion=None):
    raw = {name: (TUBE/name).read_bytes() for name in PINS}
    for path, digest in PINS.items():
        require(sha256(raw[path]).hexdigest() == digest, "changed reference " + path)
    sys.path.insert(0, str(SHORT))
    import rectangular as r

    def load(name):
        return json.loads(raw[name], object_pairs_hook=r.unique)

    short = load("rectangular/rows/provenance.json")
    previous = load("rectangular/through-32.json")
    crossing = load("crossing/summary.json")
    runs16 = load("crossing/provenance.json")["runs"]
    require(previous["passed"] is True and previous["through"] == "32" and not previous["failed"]
            and previous["binary"] == short["binaries"]["inclined-tube"]
            and previous["revision"] == short["revision"]
            and crossing["schema"] == "inclined-tube-crossing-v1" and not crossing["failed"],
            "missing prior full-archive prerequisites")
    manifest = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=r.unique)
    binary = manifest["binaries"]["inclined-tube"]
    require(manifest["revision"] == "a105c3aad4b3574c287d22b89dfbbfc604f773e2"
            and re.fullmatch("[0-9a-f]{64}", binary) and manifest["profile"] == "release"
            and manifest["lto"] == "off" and manifest["codegen_units"] == 16
            and manifest["features"] == ["moving-mesh/large-geometry-budget"], "unregistered build")
    preflight = controls(directory, manifest)
    names = {key for key, row in manifest["runs"].items() if row["group"] == "fct27f"}
    expected = {m+"-32" for m in MOTIONS}
    require(names <= expected and (names == expected if motion is None else motion+"-32" in names),
            "unexpected or missing full crossing jobs")

    def prior(key):
        run = short["runs"][key]
        r.receipt(key[:-3], 32, run, previous["binary"])
        return r.packet((SHORT/"rows"/(key+".txt.gz")).read_bytes(), run)

    with prior("seed-32") as seed_stream:
        seed_result, seed = r.read_case(seed_stream, r.FINE, "seed")
    prefix_result(seed_result, previous["cases"]["seed-32"], short["runs"]["seed-32"])
    results, endpoints, delta = {}, {}, {}
    for mode in MOTIONS if motion is None else (motion,):
        key = mode+"-32"
        run = manifest["runs"][key]
        receipt(mode, run, binary)
        packed = (directory/(key+".txt.gz")).read_bytes()
        with r.packet(packed, run) as stream, prior(key) as old:
            case, final = read_case(r, stream, old, mode, seed, previous["cases"][key], short["runs"][key])
        if mode in ("fixed", "boost"):
            endpoints[mode] = final
        del final, packed
        results[key] = dict(case, output_sha256=run["output_sha256"],
                            archived_sha256=run["archived_sha256"], workflow=run["name"])
        delta[key] = resolution(case, reference16(r, runs16, crossing, mode))
    boost = r.FINE.boost_errors(endpoints["fixed"], endpoints["boost"]) if motion is None else None
    readings = None
    if "fixed-32" in results:
        readings = paper(results["fixed-32"]["history"], raw["figure-15/readings.csv"].decode("ascii"))
    return dict(schema="inclined-tube-rectangular-crossing-v1", revision=manifest["revision"],
                binary=binary, reference_sha256=PINS, controls=preflight, motion=motion, cases=results, boost=boost,
                fine_minus_coarse=delta, figure15=readings, **outcome(results, motion, boost))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--motion", choices=MOTIONS)
    args = parser.parse_args()
    try:
        result = review(args.rows, args.motion)
        print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))
    except (OSError, EOFError, ValueError, TypeError, KeyError, IndexError, ArithmeticError, zlib.error) as exc:
        parser.exit(2, f"invalid full crossing evidence: {exc}\n")
    return int(bool(result["failed"]))


if __name__ == "__main__":
    raise SystemExit(main())
