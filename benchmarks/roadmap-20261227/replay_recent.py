#!/usr/bin/env python3
"""Replay shortlisted physical decisions, including the registered failed comparisons."""

import argparse
from hashlib import sha256
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

from verify import require, verify


ROOT = Path(__file__).resolve().parents[2]
SHEET = ROOT / "benchmarks/discs/sheet-cooled"
COSMOLOGY = ROOT / "benchmarks/cosmology"
GAS = COSMOLOGY / "coupled-box/common-viscosity"


def run(directory, command, status=0):
    proc = subprocess.run([sys.executable, "-B", *command], cwd=directory,
                          stdout=subprocess.PIPE, check=False)
    require(proc.returncode == status, f"{command} returned {proc.returncode}, expected {status}")
    return proc.stdout


def decisions(value, path=""):
    """Match the full decision inventory without rounding scientific values across platforms."""
    if type(value) is bool:
        yield path, value
    elif isinstance(value, dict):
        for key in sorted(value):
            yield from decisions(value[key], f"{path}/{key}")
    elif isinstance(value, list):
        for i, element in enumerate(value):
            yield from decisions(element, f"{path}/{i}")


def compare_record(actual, saved, path):
    """Compare every field, including IDs, checkpoint hashes and failed intervals."""
    require(type(actual) is type(saved), path+" changed type")
    if isinstance(saved, dict):
        require(actual.keys() == saved.keys(), path+" changed keys")
        for key, value in saved.items():
            compare_record(actual[key], value, f"{path}/{key}")
    elif isinstance(saved, list):
        require(len(actual) == len(saved), path+" changed length")
        for i, value in enumerate(saved):
            compare_record(actual[i], value, f"{path}/{i}")
    elif isinstance(saved, float):
        # A change in amplitude ratio and the cloud's quadrature change
        # both subtract order-one values computed with hypot. CPython 3.9
        # and 3.12 round those inputs differently. The readers apply the
        # original physical bounds before this cross-version comparison.
        growth_pair = ("/versus_integrated/growth/" in path
                       or (path.startswith("moving magnetic ") and "/comparisons/" in path
                           and "/volume/growth/" in path))
        difference = growth_pair and path.endswith("/amplitude_ratio")
        quadrature = path.startswith("cloud projection/cases/") and path.endswith("/integration_change")
        rounding = 2*math.ulp(1.) if difference or quadrature else 1e-16
        require(math.isfinite(actual) and math.isclose(actual, saved, rel_tol=1e-12, abs_tol=rounding),
                f"{path}: {actual} vs {saved}")
    else:
        require(actual == saved, path+" changed value")


def reproduce(directory, command, stored, expected):
    archive = json.loads((directory / stored).read_bytes())
    require(archive["passed"] is expected, f"{stored}: wrong archived verdict")
    result = json.loads(run(directory, command, int(not expected)))
    require(result["passed"] is expected and list(decisions(result)) == list(decisions(archive)),
            f"{stored}: changed decision or missing record")
    for key in ("cases", "comparison", "policies", "previous"):
        if key in archive:
            require(set(result[key]) == set(archive[key]), f"{stored}: incomplete {key}")
    return result


def sheet():
    for reader, folder, stored in [("check.py", "rows", Path(".")), ("finer.py", "finer", Path("finer"))]:
        nulls = reproduce(SHEET, [reader, folder, "--nulls"], stored / "nulls.json", True)
        require(len(nulls["cases"]) == 4, "incomplete laminar controls")
    early = reproduce(SHEET, ["check.py", "rows"], "results.json", False)
    fine = reproduce(SHEET, ["finer.py", "finer"], "finer/results.json", True)
    require(len(early["cases"]) == 14 and len(fine["cases"]) == 16, "missing sheet trajectory")
    require(all(v["passed"] for v in early["cases"].values()), "original individual controls")
    require(set(early["comparison"]) == set(fine["comparison"]) == {"g2", "g53"}, "gas inventory")
    for name in early["comparison"]:
        require(not early["comparison"][name]["passed"] and fine["comparison"][name]["passed"],
                f"{name}: wrong resolution decision")
    return {"64_squared": early["passed"], "128_squared": fine["passed"]}


def matched():
    campaigns = json.loads(run(COSMOLOGY, ["replay_matched_boxes.py", "--source", "bundle", "--json"]))["campaigns"]
    require([c["particles_per_side"] for c in campaigns] == [32, 64], "matched protocol inventory")
    counts = [c["power_comparisons"]["matched"]["passed"] for c in campaigns]
    require(counts == [0, 6] and not any(c["matched_gate_passed"] for c in campaigns), "matched history")
    reference = ROOT / "tests/reference/c1_nonlinear_clock/matched-history.json"
    run(COSMOLOGY, ["nonlinear-clock/history.py", str(reference)])
    starts = run(COSMOLOGY, ["nonlinear-clock/adaptive_packets.py"]).splitlines()
    require(len(starts) == 5, "high-redshift inventory")
    ledgers = ROOT / "tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/clocks"
    compact = {}
    for key in ("coarse", "local", "fine", "mesh"):
        record = json.loads(run(COSMOLOGY, ["nonlinear-clock/adaptive_clocks.py", "--case", key]))
        compare_record(record, json.loads((ledgers/key/"summary.json").read_bytes()), key+" clock")
        require(record["coverage"] == "partial" and not record["full_receipts_checked"]
                and list(record["cases"]) == [key] and len(record["unreviewed_cases"]) == 4,
                key+" partial coverage")
        observed = record["cases"][key]
        clock = observed["clock"]
        require(len(observed["intervals"]) == 3 and clock["mixed_steps"] > 0
                and all(abs(math.fsum(e["particle_log_a_fraction_per_bin"])-1.) <= 1e-12
                        for e in observed["intervals"]), key+" clock intervals")
        compact[key] = {k: clock[k] for k in ("steps", "mixed_steps", "highest_bin", "total_pair_kicks")}
    return {"matched_bands_32_and_64": counts, "early_controls": len(starts), "compact_clocks": compact}


def particle_clocks():
    """Check ID-matched output hashes. Native catalogues are needed to recompute the norms."""
    root = COSMOLOGY/"nonlinear-clock"
    folder = root/"particle-clocks"
    jobs = json.loads(run(root/"opening/trajectories", ["receipts.py"]))
    require(len(jobs["early"]) == 6 and len(jobs["late"]) == 10, "opening trial matrix")
    archive = ROOT/"tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46"
    digest = lambda path: sha256(path.read_bytes()).hexdigest()
    data = json.loads((folder/"three.json").read_bytes())
    require(digest(folder/"three.json") == "bb3e81f1b61dcc6dbfc396aea6d8e92c8ca380d81791d0d2ad7c3a9eeb58d2f2"
            and digest(folder/"displacement.png") == "8c8dcf18aee5093a1926cbe7d26de4a91f17956a65b1c4d94c635062941fb8ad"
            and data["controls"] == digest(folder/"controls/provenance.json")
            and data["launch"] == digest(archive/"launch.json") and data["particles"] == 64**3
            and set(data["histories"]) == {"coarse", "fine", "local"}, "particle clock scope")
    for key, evidence in data["histories"].items():
        case = archive/"clocks"/key
        meta = json.loads((case/"verified.json").read_bytes())
        raw = case/"progress.json"
        row = json.loads(raw.read_bytes())
        require(meta["name"] == evidence["workflow"]
                and meta["output_sha256"] == digest(raw) == evidence["output"]
                and [row["files"][f"particles-{i:04}.csv"] for i in range(4)] == evidence["snapshots"]
                and row["epochs"][1:] == [e["scale_factor"] for e in data["epochs"]], key+" ID comparison")
    return dict(particle_snapshots=9, native_norms_recomputed=False, opening_launches=sum(map(len, jobs.values())))


def heating():
    result = reproduce(GAS, ["refinement.py", "--portable", "refinement"],
                       "refinement/linux-audit.txt", False)
    require(len(result["cases"]) == 24 and result["mesh_pass"] and result["accounting_pass"]
            and result["physical_pass"] and not result["clock_pass"], "wrong heat verdict")
    failures = [(policy, n) for policy, record in result["policies"].items()
                for n, row in record["clock_absolute_differences"].items() if not row["passed"]]
    require(failures == [("linear", "16")], "wrong failed clock")
    tail = reproduce(GAS, ["time_tail.py", "tail"], "tail/results.json", True)
    require(tail["clock_pass"] and tail["physical_pass"] and tail["accounting_pass"]
            and not tail["previous"]["linear"]["passed"]
            and tail["previous"]["drift"]["passed"], "wrong short-interval comparison")
    for policy in ("drift", "linear"):
        for clock in (1536, 3072):
            for suffix in ("csv", "visc"):
                name = f"{policy}-scaled-16-{clock}.{suffix}"
                require((GAS/"tail"/name).read_bytes() == (GAS/"tail-attempt"/name).read_bytes(),
                        f"{name}: earlier completed run changed")
    return {"grid": result["mesh_pass"], "original_clock": result["clock_pass"],
            "failed": failures, "finer_clock_16": tail["clock_pass"]}


def diagnostics():
    onset_dir = SHEET.parent / "sheet-onset"
    onset = json.loads(run(onset_dir, ["failure.py"]))
    require(list(decisions(onset)) == list(decisions(json.loads((onset_dir/"through-6.json").read_bytes())))
            and not onset["passed"] and onset["transport"] is None
            and sum("stop" in v for v in onset["cases"].values()) == 4, "onset failure inventory")
    dust = reproduce(SHEET.parent/"dust-flux/lanes", ["check_lanes.py", "logs"], "results.json", True)
    opening = COSMOLOGY / "nonlinear-clock/opening"
    report = json.loads(run(opening, ["review_opening.py", "rows"]))
    require(report == json.loads((opening/"results.json").read_bytes())
            and report["engineering_checks_passed"], "opening record")
    split = json.loads(run(GAS/"source-split", ["split.py"]))
    require(len(split["cases"]) == 30, "work split inventory")
    covariance = GAS/"covariance"
    with tempfile.TemporaryDirectory() as path:
        for n in (16, 32, 64):
            (Path(path)/f"{n}.json").write_bytes((covariance/"rows"/f"{n}.txt").read_bytes())
        replay = json.loads(run(covariance, ["review.py", path]))
    saved = json.loads((covariance/"rows/comparison.txt").read_bytes())
    require(set(replay["grids"]) == set(saved["grids"]) == {"16", "32", "64"}, "covariance grids")
    for n, result in replay["grids"].items():
        require(result["sha256"] == saved["grids"][n]["sha256"], "reference hash")
        for method in ("drift", "linear"):
            row = result[method]["matched"]["summary"]
            require(row["nominal_force_error"]["relative_l1"] < row["paired_force_error"]["relative_l1"],
                    f"force comparison changed on {n}, {method}")
    return dict(onset=onset["passed"], signed_dust=dust["passed"], openings=len(report["epochs"]),
                layer_histories=len(split["cases"]), force_comparisons=6)


def entropy():
    folder = ROOT / "benchmarks/m4/adaptation/volume/work/entropy"
    data = reproduce(folder, ["transport.py", "rows"], "results.json", True)
    archived = json.loads((folder/"results.json").read_bytes())
    require(data["revision"] == archived["revision"] and data["binary"] == archived["binary"]
            and set(data["cases"]) == {"off", "4", "8"}, "entropy run inventory")
    for key, case in data["cases"].items():
        rows = case["steps"]
        require([r["checkpoint"] for r in rows] ==
                [r["checkpoint"] for r in archived["cases"][key]["steps"]]
                and len(rows) == 4 and all(r["face_count"] == 537 for r in rows),
                f"{key}: changed endpoint or face count")
        for estimator, count in (("up", 40), ("mean", 112)):
            require(sum(r["residual"][estimator]["negative"] for r in rows) == count,
                    f"{key}: changed residual signs")
        require(case["change"] > 0 and case["residual_l1"]["up"] < case["residual_l1"]["mean"],
                f"{key}: changed passive transport comparison")
    return {"checkpoints": 12, "face_updates": 12 * 537}


def rotation():
    folder = ROOT / "benchmarks/gravity/blob-surface"
    report = json.loads(run(folder, ["specific.py"]))
    require(report == json.loads((folder/"grid/specific.json").read_bytes()),
            "changed spin decomposition")
    for sign in ("plus", "minus"):
        key = sign + "-gravity"
        delta = report["differences"][key]["grid"]
        require(report["cases"]["8-32"][key]["measured"] < 0 <
                report["cases"]["16-32"][key]["measured"]
                and delta["terms"]["face"] > delta["measured"] > 0,
                "changed direction of the angular momentum difference")
    return {"core_budgets": sum(len(r) for r in report["cases"].values())}


def limits():
    folder = SHEET.parent / "sheet-onset/limits"
    report = reproduce(folder, ["limits.py", "rows"], "results.json", True)
    require(len(report["cases"]) == 4 and report["samples"] == 282
            and report["complete_windows"] == 16, "CFL sample inventory")
    for key, case in report["cases"].items():
        stop = case["rejected"]
        require(stop["stage"] == 2 and max(stop["signal_cost"], stop["transport_cost"]) < 0.9
                < stop["total"] and stop["thermal_cost"] > max(stop["signal_cost"], stop["viscous_cost"])
                and case["max_scaled_errors"]["trajectory"] == 0., f"{key}: changed limiting stage")
    stages = sum(case["evaluated_stages"] for case in report["cases"].values())
    require(stages == 13442, "stage inventory")
    return {"rejections_reproduced": 4, "stage_evaluations": stages}


def dyadic():
    folder = SHEET.parent / "sheet-onset/dyadic"
    original = json.loads((folder/"through-6.json").read_bytes())
    report = json.loads(run(folder, ["sampling.py", "rows"]))
    stored = json.loads((folder/"sampling.json").read_bytes())
    require(list(decisions(report)) == list(decisions(stored))
            and report["transport"] is None and not report["numerical"] and not report["passed"]
            and len(report["cases"]) == 12, "dyadic decisions")
    keys = [k for k in original["cases"] if "-axis-" not in k]
    failures = report["registered_failures"]
    require(len(keys) == 8 and sorted(failures["energy"]) ==
            sorted(k+"/"+span for k in keys for span in ("4-5", "5-6"))
            and sorted(failures["pressure"]) == sorted(k+"/4-5" for k in keys if k.startswith("g2-")),
            "changed failed windows")
    for key in failures["energy"]:
        case, span = key.split("/")
        q = report["cases"][case][span]["quadrature"]
        require(set(q) == {"trapezoid_16", "trapezoid_8", "simpson_16", "simpson_8"}
                and all(v["residual_over_cooling"] > .1 for v in q.values()),
                key+" sampling sensitivity")
    return dict(trajectories=len(report["cases"]), energy_failures=len(failures["energy"]),
                pressure_failures=len(failures["pressure"]), transport=report["transport"])


def trace():
    folder = SHEET.parent / "sheet-onset/trace"
    saved = json.loads((folder/"results.json").read_bytes())
    report = json.loads(run(folder, ["compare.py", "rows"], 1))
    compare_record(report, saved, "sheet trace")
    require(len(report["baseline"]["failed_windows"]) == 16 and not report["baseline"]["passed"]
            and report["transport"] is None and len(report["cases"]) == 12
            and report["passed"] is report["numerical"] is (not report["failed_windows"]),
            "changed trace decision")
    require(set(report["controls"]) == {f"control-{gas}-lead-256-6" for gas in ("g2", "g53")}
            and all(r["physical_identity"] and not r["original_passed"] for r in report["controls"].values()),
            "changed baseline controls")
    for key, case in report["cases"].items():
        require(case["physical_identity_through"] == (6 if "-axis-" in key else 0)
                and len(case["windows"]) == 7 and set(case["checkpoints"]) == {"6"}
                and case["windows"].keys() == report["signed_changes"][key].keys(),
                key+" trace comparison")
    sensitivity = json.loads(run(folder, ["sensitivity.py", "rows"]))
    compare_record(sensitivity, json.loads((folder/"sensitivity.json").read_bytes()), "trace averaging")
    failures = sensitivity["registered_failures"]
    expected = {f"g2-{mode}-{cap}-6/4-5" for mode in ("lead", "phase") for cap in (256, 512)}
    require(not failures["energy"] and set(failures["pressure"]) == expected
            and expected == set(report["failed_windows"]), "changed pressure window inventory")
    return dict(trajectories=12, failed_windows=len(report["failed_windows"]),
                passed=report["passed"], transport=report["transport"])


def cadence():
    folder = SHEET.parent / "sheet-onset/cadence"
    saved = json.loads((folder/"results.json").read_bytes())
    report = json.loads(run(folder, ["cadence.py", "rows"], int(not saved["passed"])))
    compare_record(report, saved, "sheet sampling")
    earlier = {f"g2-{mode}-{cap}-6/4-5" for mode in ("lead", "phase") for cap in (256, 512)}
    require(report["through"] == 6 and not report["baseline"]["passed"]
            and set(report["baseline"]["failed_windows"]) == earlier and report["transport"] is None
            and report["passed"] is report["numerical"] is (not report["failed_windows"]),
            "changed sampling comparison")
    histories = report["cases"]
    require(len(histories) == 12 and all(h["physical_identity"] and len(h["windows"]) == 7
            and h["fine_samples"] == 385 and h["thermal_samples"] == h["legacy"]["steps"]+1
            for h in histories.values()), "sample inventory")
    old, failed = set(), set()
    for key, case in histories.items():
        for span, window in case["windows"].items():
            require(set(window["samples"]) == {"16", "32", "64"}
                    and len(window["tests"]) == 6 and window["passed"] == all(window["tests"].values()),
                    key+" "+span+" cadence inventory")
            if not window["samples"]["16"]["passed"]:
                old.add(key+"/"+span)
            if not window["passed"]:
                failed.add(key+"/"+span)
    require(old == earlier and failed == set(report["failed_windows"]), "window identities")
    return dict(windows=84, previous_failed=len(old), failed=len(failed),
                accepted_steps=sum(c["legacy"]["steps"] for c in histories.values()))


def tube_faces():
    folder = ROOT / "benchmarks/m2/inclined-tube/faces"
    profiles = {"drift", "resolved", "cold", "compact", "linear", "screened"}
    prior = {}
    for length, name in [(64, "short.json"), (512, "results.json")]:
        saved = json.loads((folder/name).read_bytes())
        report = json.loads(run(folder, ["faces.py", "rows", "--through", str(length)],
                                int(not saved["passed"])))
        compare_record(report, saved, "tube profiles "+str(length))
        require(report["through"] == length and report["passed"] is (not report["failed"]),
                name+" changed tube verdict")
        cases = report["cases"]
        expected = {f"{p}-{n}" for p in profiles for n in (64, 512) if n <= length}
        require(set(cases) == expected and all(cases[k] == v for k, v in prior.items()),
                name+" tube inventory")
        for key in expected:
            steps = int(key.split("-")[-1])
            row = cases[key]
            require(len(row["history"]) == 1+steps//64 and row["stages"]["count"] == 2*steps
                    and len(row["stages"]["saved_start_checks"]) == steps//64 and
                    [s["step"] for s in row["history"] if "figure15" in s] ==
                    [i for i in [64, 256, 512] if i <= steps], key+" incomplete trajectory")
        prior = cases
    return dict(histories=len(prior), failed=report["failed"])


def induction(through):
    folder = ROOT/"benchmarks/m2/inclined-tube/faces/induction"
    profiles = {"drift", "resolved", "cold", "compact", "linear", "screened"}
    controls = json.loads((folder/"rust-controls/provenance.json").read_bytes())
    prior = {}
    for steps, name in ((64, "short.json"), (512, "results.json")):
        if steps > through:
            break
        report = json.loads(run(folder, ["induction.py", ".", "--through", str(steps)]))
        compare_record(report, json.loads((folder/name).read_bytes()), "induction "+str(steps))
        meta = json.loads((folder/f"steps-{steps}/provenance.json").read_bytes())
        cases = report["cases"]
        keys = {f"{p}-{n}" for p in profiles for n in (64, 512) if n <= steps}
        require(report["through"] == steps and report["passed"] and set(cases) == keys
                and all(cases[k] == v for k, v in prior.items())
                and meta["revision"] == controls["revision"] == report["revision"]
                and meta["build_job"] == controls["build_job"]
                and meta["source_tgz_sha256"] == controls["source_tgz_sha256"], "induction release")
        for key, job in meta["runs"].items():
            case = cases[key]
            require(case["native_sha256"] == job["output_sha256"]
                    and [r["step"] for r in case["history"]] == list(range(64, steps+1, 64)),
                    key+" induction history")
        prior = cases
    return dict(histories=len(prior), stages=sum(2*int(k.split("-")[1]) for k in prior))


def rectangular(last):
    folder = ROOT / "benchmarks/m2/inclined-tube/rectangular"
    prior = {}
    for level, count in (("seed", 2), ("16", 5), ("32", 8)):
        saved = json.loads((folder/f"through-{level}.json").read_bytes())
        report = json.loads(run(folder, ["rectangular.py", "rows", "--through", level],
                                int(not saved["passed"])))
        compare_record(report, saved, f"rectangular tube {level}")
        cases = report["cases"]
        require(report["through"] == level and len(cases) == count
                and all(cases[k] == v for k, v in prior.items())
                and report["passed"] == (not report["failed"]), "tube release inventory")
        for key, case in cases.items():
            motion, n = key.split("-")
            if motion != "seed":
                require(case["stages"]["count"] == 8*int(n)
                        and len(case["history"]) == (9 if n == "16" else 3)
                        and case["history"][-1]["time"] == 1/16, key+" tube coverage")
        prior = cases
        if level == last:
            break
    return dict(cases=len(prior), failed=report["failed"],
                stages=sum(c["stages"]["count"] for c in prior.values() if "stages" in c))


def material_budget():
    """Rebuild the localized balance without revising any ideal jump verdict."""
    folder = COSMOLOGY/"coupled-box/material/crossing/budget"
    saved = json.loads((folder/"results.json").read_bytes())
    report = json.loads(run(folder, ["budget.py"]))
    compare_record(report, saved, "material budget")
    calibration = report["calibration"]["cases"]
    cases = report["cases"]
    require(len(calibration) == 6 and set(cases) == {"64-384", "128-384", "128-768"}
            and report["ideal_shock_accepted"] is None, "material budget coverage")
    for case in cases.values():
        sides = case["sides"]
        require(set(sides) == {"left", "right"}
                and all(len(side["rows"]) == 187 for side in sides.values()),
                "material budget intervals")
    affine = folder/"affine"
    paths = json.loads(run(affine, ["paths.py"]))
    compare_record(paths, json.loads((affine/"results.json").read_bytes()), "thermal paths")
    require(paths["histories"].keys() == cases.keys() and paths["coupled_solution"] is False
            and set(paths["windows"]) == {"pre", "fold", "post", "late"}, "imposed paths")
    for side in ("left", "right"):
        screens = [case["native"][side] for case in paths["histories"].values()]
        require(sum(c["rows"] for c in screens) == 751
                and all(c["original_overlap"] == c["imposed_overlap"] == 0 for c in screens),
                "material jump inventory")
    return dict(calibrations=len(calibration), sheets=len(cases), intervals_per_side=187,
                post_fold_per_side=751)


def tube_launch():
    """Verify the immutable launch before or after collecting all three crossings."""
    folder = ROOT/"benchmarks/m2/inclined-tube/rectangular/full"
    rows = folder/"rows"
    raw = (folder/"launch.json").read_bytes()
    require(sha256(raw).hexdigest() == "99e65130ab2cf0601838ea64234836184cbed91be5e8504a3ac82b9c9fc11974",
            "changed N32 tube launch")
    launch = json.loads(raw)
    binary = "3508047864a98ddbc303094c2294cd1f7fce2386c1887618aa75ee40bc5d5b2c"
    manifest = json.loads((rows/"provenance.json").read_bytes())
    controls = {k: v for k, v in manifest["runs"].items() if v["group"] != "fct27f"}
    binaries = {k: v for k, v in manifest["binaries"].items() if k != "inclined-tube"}
    prior = dict(manifest, runs=controls, binaries=binaries)
    encoded = (json.dumps(prior, sort_keys=True, indent=2)+"\n").encode()
    previous = (folder.parent/"through-32.json").read_bytes()
    require(sha256(encoded).hexdigest() == launch["controls_sha256"]
            and sha256(previous).hexdigest() == launch["previous_sha256"]
            and json.loads(previous)["passed"] is True
            and manifest["revision"] == launch["revision"]
            and manifest["features"] == launch["features"], "tube launch prerequisites")
    spec = importlib.util.spec_from_file_location("tube_full", folder/"full.py")
    full = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(full)
    counts = full.controls(rows, prior)
    require(counts == {"fct27q": 8, "fct27e": 8, "fct27t": 6, "fct27w": 1}
            and all(sha256((full.TUBE/name).read_bytes()).hexdigest() == digest
                    for name, digest in full.PINS.items()), "tube controls or reference hashes")
    expected = {mode+"-32" for mode in ("fixed", "comoving", "boost")}
    published = set(manifest["runs"]) - set(controls)
    complete = (folder/"results.json").is_file()
    require(set(launch["runs"]) == expected and published == (expected if complete else {"fixed-32"})
            and {p.name for p in rows.glob("*.txt.gz")} == {k+".txt.gz" for k in published}
            and manifest["binaries"].get("inclined-tube") == binary,
            "incomplete N32 tube release")
    for key, job in launch["runs"].items():
        require(job["name"] == f"om26-fct27f-{key}.1" and job["inputs"] == {"solver": binary}
                and job["args"] == ["timeout", "28800", "./solver", "rectangular-crossing",
                                    key[:-3], "32", "4"]
                and job["threads"] == job["cpu"] == 4 and job["memory"] == "12Gi", key+" tube launch")
        if key in published:
            receipt = manifest["runs"][key]
            require(all(receipt[k] == v for k, v in job.items()), key+" changed workflow")
    fixed = json.loads((folder/"fixed.json").read_bytes())
    require(sha256((folder/"fixed.png").read_bytes()).hexdigest() ==
            "c34f1861c639c401266567c2c068d7a1900580ab9a6ef925278ec2b02c186870", "changed N32 plot")
    require(fixed["case_passed"] is True and fixed["passed"] is None and not fixed["complete"]
            and fixed["boost"] is None and fixed["motion"] == "fixed" and not fixed["failed"]
            and set(fixed["cases"]) == {"fixed-32"} and set(fixed["figure15"]) == {"B2", "Bz"}
            and all(len(panel) == 5 and not any(row["inside_stroke"] for row in panel)
                    for panel in fixed["figure15"].values()), "single fixed-grid result")
    passed = None
    if complete:
        saved = json.loads((folder/"results.json").read_bytes())
        report = json.loads(run(folder, ["portable.py", "rows"], int(not saved["passed"])))
        compare_record(report, saved, "full rectangular tube")
        require(report["complete"] is True and report["passed"] is (not report["failed"])
                and set(report["cases"]) == expected, "N32 full crossing coverage")
        for field in ("cases", "fine_minus_coarse"):
            compare_record(report[field]["fixed-32"], fixed[field]["fixed-32"], "N32 fixed "+field)
        compare_record(report["figure15"], fixed["figure15"], "N32 Figure 15")
        passed = report["passed"]
    else:
        report = json.loads(run(folder, ["portable.py", "rows", "--motion", "fixed"]))
        compare_record(report, fixed, "N32 fixed grid")
    energy = json.loads(run(folder, ["energy.py"]))
    compare_record(energy, json.loads((folder/"energy.json").read_bytes()), "translated field energy")
    require(set(energy) == {"16", "32"} and len(energy["16"]["history"]) == 17
            and len(energy["32"]["history"]) == 7
            and energy["32"]["native_sha256"] == fixed["cases"]["fixed-32"]["output_sha256"],
            "translated state inventory")
    return dict(controls=sum(counts.values()), launched=len(expected), complete=complete, passed=passed,
                fixed_passed=fixed["case_passed"], outside_printed_stroke=10, translated_frames=24)


def softening_launch(recompute):
    folder = COSMOLOGY/"nonlinear-clock/softening/histories"
    report = json.loads((folder/"short.json").read_bytes())
    launch = json.loads((folder/"launch.json").read_bytes())
    require(launch["short_sha256"] == sha256((folder/"short.json").read_bytes()).hexdigest()
            and report["released"] == {"eps005": True, "eps020": True}
            and set(launch["runs"]) == set(report["late"]) == set(report["early"])
            and len(launch["runs"]) == 8, "softening launch coverage")
    for stage in ("early", "late"):
        manifest = (folder/stage/"provenance.json").read_bytes()
        require(sha256(manifest).hexdigest() == report["manifests"][stage], stage+" provenance")
        for key, job in json.loads(manifest)["runs"].items():
            require(job["name"] == launch["runs"][key][stage], stage+" reference "+key)
    if recompute:
        replay = json.loads(run(folder, ["release.py", "--launch"]))
        require(replay["admitted"] == launch["admitted"]
                and replay["workflows"] == sorted(r["name"] for r in launch["runs"].values()),
                "changed admission")
    return dict(early=len(report["early"]), late=len(report["late"]), accepted=len(launch["runs"]),
                replayed_decisions=recompute)


def archived_profiles(recompute):
    root = SHEET.parent/"riols-comparison"
    data = json.loads(run(root/"sampling", ["sampling.py"]))
    compare_record(data, json.loads((root/"sampling/results.json").read_bytes()), "centroid sampling")
    profiles = json.loads((root/"profiles/results.json").read_bytes())
    if recompute:
        compare_record(json.loads(run(root/"profiles", ["profiles.py"])), profiles, "archived profiles")
    require(set(data["cases"]) == {"e-100", "f-100", "d-100", "g-100", "d-50", "w-50"}
            and set(profiles["cases"]) == set("efdg") and data["cases"]["g-100"]["unresolved_upper_limit"]
            and data["simultaneous_crossing_over_fitted_gas_height"] is None
            and data["dust_velocity_covariance"] is None, "missing sampling limitations")
    for key, row in profiles["cases"].items():
        other = data["cases"][key+"-100"]["dust_map"]
        native = row["dust_endpoint"]["native"]
        require(row["simultaneous_Hd_over_Hg"] is None and native["bins"] == 60, key+" gas window")
        for field in ("Hd", "minus", "plus", "rms", "column"):
            recorded = native[field]["distance"] if field in ("minus", "plus") else native[field]
            compare_record(recorded, other["map_rms" if field == "rms" else field], key+" "+field)
    return dict(windows=len(data["cases"]), endpoints=len(profiles["cases"]), refit_gas=recompute)


def volume_adjoint():
    folder = COSMOLOGY/"volume-expansion/adjoint"
    result = json.loads(run(folder, ["adjoint.py", "../rows"]))
    compare_record(result, json.loads((folder/"results.json").read_bytes()), "moving-volume force")
    samples = [tick for case in result["samples"].values() for tick in case["snapshots"]]
    require(result["analytic_kernel_only"] is True and len(samples) == 5
            and all(t["transverse_probe"]["abs_face_mass_rate"] > 0 for t in samples),
            "frozen force sample coverage")
    return dict(archived=len(samples), transverse=len(samples))


def check_launch(folder, filename, pin, prerequisite, controls, commands, group, cpu, memory):
    """Bind the submitted jobs to the actual prerequisite, solver and independent checks."""
    data = (folder/filename).read_bytes()
    require(sha256(data).hexdigest() == pin, "changed launch "+filename)
    record = json.loads(data)
    require(record["controls"].keys() == controls.keys() and record["runs"].keys() == commands.keys()
            and sha256((folder/"PROTOCOL.md").read_bytes()).hexdigest() == record["protocol"]
            and record["prerequisite"] == sha256((folder/prerequisite).read_bytes()).hexdigest(),
            "launch prerequisite "+filename)
    for name, count in controls.items():
        raw = (folder/name/"provenance.json").read_bytes()
        meta = json.loads(raw)
        require(sha256(raw).hexdigest() == record["controls"][name] and len(meta["runs"]) == count
                and all(job["return_code"] == 0 for job in meta["runs"].values())
                and (name != "rust-controls" or meta["revision"] == record["revision"]),
                "launch controls "+name)
    for name, args in commands.items():
        job = record["runs"][name]
        require(job["name"] == f"om26-{group}-{name}.1" and job["args"] == args
                and job["inputs"] == {"solver": record["binary"]} and job["memory"] == memory
                and job["cpu"] == job["threads"] == cpu, "launch command "+name)
    return dict(submitted=len(commands), controls=sum(controls.values()))


def paired_material(last, full):
    folder = COSMOLOGY/"coupled-box/material/crossing/paired"
    launches = {
        98: "b9eae0f3f620b197e75f9d1672b732858f5087b877e3c9be54fba271038498ec",
        128: "e7490d1cc7d83945d04241eaa3732485395150d1c007f20fcdd9d43279f62818",
        192: "6ba6a9fa26ecc8763c86493bfb85be7220e161c85d6f55bf27a9537489e9f487",
    }
    meta = json.loads((folder/"rows/provenance.json").read_bytes())
    prerequisite, previous = "../refine/through-98.json", None
    inputs, released, stages = set(), set(), {}
    for level, pin in launches.items():
        name = f"launch-{level}.json"
        commands = {f"paired-128-{clock}-{level}":
                    ["timeout", "1800", "./solver", "paired", "128", clock, str(level)]
                    for clock in ("384", "768")}
        check_launch(folder, name, pin, prerequisite, {"controls": 9, "rust-controls": 30},
                     commands, f"pac27r{level}", 1, "2Gi")
        if level > last:
            break
        launch = json.loads((folder/name).read_bytes())
        prerequisite = f"through-{level}.json"
        blob = (folder/prerequisite).read_bytes()
        report = json.loads(blob)
        if full:
            actual = json.loads(run(folder, ["paired.py", "rows", "--through", str(level)]))
            compare_record(actual, report, f"paired material {level}")
        require(report["through"] == level and report["passed"] and report["prior_sha256"] == previous
                and report["cases"].keys() == commands.keys()
                and report["revision"] == launch["revision"] == meta["revision"]
                and report["binary"] == launch["binary"] == meta["binaries"]["sheet-force"],
                "paired material release")
        previous = sha256(blob).hexdigest()
        for path, digest in report["native_pins"].items():
            require(sha256((folder.parent/"refine"/(path+".json")).read_bytes()).hexdigest() == digest,
                    "paired material reference "+path)
        intervals = 0
        for key, case in report["cases"].items():
            job = meta["runs"][key]
            count = level*case["clock"]//192
            require(all(job[k] == v for k, v in launch["runs"][key].items() if k != "created_utc")
                    and all(job[k] == case[k] for k in ("archived_sha256", "output_sha256"))
                    and case["passed"] and case["steps"] == count and case["boundaries"] == count+1
                    and case["prefix_sha256"].keys() == stages.keys()
                    and len(case["iterations"]) == len(case["undamped_residual"]) == count
                    and max(case["iterations"]) <= 32 and max(case["undamped_residual"]) <= 5e-13
                    and case["scalar_crosscheck_max"] <= 1e-11
                    and all(row["max_identity_error"] <= 1e-10 for row in case["response"].values()),
                    "paired material "+key)
            inputs.add(case["initial_sha256"])
            released.add(key)
            intervals += count
        frames = len(report["physical_intervals"]["rows"])
        require(frames == 2*max(0, 2*level-196), "paired interval coverage")
        stages[str(level)] = dict(intervals=intervals, flank_samples=frames)
    require(len(inputs) == 1 and str(last) in stages and released == meta["runs"].keys(),
            "paired material stages")
    require(sha256((folder/"support.png").read_bytes()).hexdigest()
            == "45cfdbe753fec42d853b7d3c58ae2b680c52f9eb4680247229aa8d5c5ad8aa94",
            "changed paired pressure plot")
    for clock, overlap in ((384, 140), (768, 279)):
        case = report["cases"][f"paired-128-{clock}-{last}"]
        require(len(case["profiles"]["screen"]["simultaneous_steps"]) == overlap,
                "paired native jump count")
        for side in ("left", "right"):
            groups = report["physical_intervals"]["summaries"][side]["groups"]
            for kind in ("log", "eos"):
                require(groups[f"{clock}_{kind}"]["counts"] == dict(entropy_disjoint=68,
                        incompatible_jump=110, no_separated_flanks=10), "paired interval jump count")
    return stages


def gas_blast(last, recompute):
    folder = ROOT/"benchmarks/m2/c03/live-blast"
    previous = {}
    for level, count in (("seed", 2), ("8", 5), ("16", 8)):
        saved = json.loads((folder/f"through-{level}.json").read_bytes())
        if recompute:
            data = json.loads(run(folder, ["live_blast.py", "rows", "--through", level],
                                  int(not saved["passed"])))
            compare_record(data, saved, "live blast "+level)
        rows = saved["cases"]
        require(len(rows) == count and saved["through"] == level
                and saved["passed"] == (not saved["failed"])
                and all(v == rows[k] for k, v in previous.items()), "blast release "+level)
        for key, row in rows.items():
            mode, n = key.split("-")
            require(row["steps"] == (0 if mode == "seed" else 16*int(n)), key+" blast steps")
        previous = rows
        if level == last:
            break
        require(saved["passed"], "blast prerequisite "+level)
    clocks = folder/"clocks"
    reference = json.loads((clocks/"references.json").read_bytes())
    if recompute:
        compare_record(json.loads(run(clocks, ["clocks.py"])), reference, "blast CT clocks")
    tables = reference["original"]
    require(reference["passed"] and not reference["failed"]
            and reference["original_sha256"] == sha256((folder/"through-16.json").read_bytes()).hexdigest()
            and {n: len(row["cases"]) for n, row in tables.items()} == {"8": 3, "16": 2}
            and all(row["passed"] and all(case["magnetic_sign"] == -1 for case in row["cases"].values())
                    for row in tables.values()), "blast CT motion comparisons")
    commands = {mode+"-16": ["timeout", "7200", "./solver", "live-blast", mode, "16", "4", "half"]
                for mode in ("fixed", "planes", "boost")}
    half = check_launch(clocks, "launch.json",
                        "1cbcf4efd73b71a2bc1b9bf69ead76c5b0395f19187b7fd503865574539ebc6a",
                        "references.json", {"controls": 3, "original-controls": 7,
                                            "reference-controls": 6, "rust-controls": 7},
                        commands, "hbl27r", 4, "8Gi")
    launch = json.loads((clocks/"launch.json").read_bytes())
    raw = (clocks/"rows/provenance.json").read_bytes()
    meta = json.loads(raw)
    fine = json.loads((clocks/"results.json").read_bytes())
    if recompute:
        compare_record(json.loads(run(clocks, ["clocks.py", "rows"])), fine, "blast half step")
    require(fine["passed"] and not fine["failed"] and fine["boost"]["passed"]
            and fine["manifest_sha256"] == sha256(raw).hexdigest()
            and fine["revision"] == meta["revision"] == launch["revision"]
            and fine["binary"] == meta["binaries"]["m2c-c03-initial"] == launch["binary"]
            and fine["original"] == tables and set(fine["signs"]) == set(tables["16"]["cases"])
            and all(row == dict(original=-1, half=-1) for row in fine["signs"].values())
            and fine["cases"].keys() == commands.keys() == meta["runs"].keys(), "blast half release")
    for key, case in fine["cases"].items():
        job = meta["runs"][key]
        require(all(job[k] == value for k, value in launch["runs"][key].items() if k != "created_utc")
                and job["output_sha256"] == case["output_sha256"] and job["name"] == case["workflow"]
                and case["initial"]["sha256"] == previous[key]["initial"]["sha256"]
                and case["steps"] == 512 and set(case["checkpoints"]) == {"initial", "midpoint", "final"}
                and all(case["stages"][stage]["count"] == 512 for stage in ("predictor", "corrector")),
                key+" blast half history")
    half.update(verified=len(fine["cases"]), steps=512)
    return dict(cases=len(previous), failed=saved["failed"], remap=recompute, ct_tables=5, half=half)


def moving_magnetic():
    folder = COSMOLOGY / "volume-expansion/magnetic"
    prior = {}
    for level, count in zip("abcd", (2, 6, 8, 12)):
        saved = json.loads((folder/f"through-{level}.json").read_bytes())
        report = json.loads(run(folder, ["magnetic.py", "rows", "--through", level]))
        compare_record(report, saved, f"moving magnetic {level}")
        cases = report["cases"]
        require(report["through"] == level and report["passed"] and len(cases) == count
                and all(cases[k] == v for k, v in prior.items()), "moving magnetic inventory")
        for key, case in cases.items():
            steps = int(key.split("-")[-1])
            require(len(case["states"]) == steps+1 and len(case["steps"]) == steps
                    and ("restart" in case) == (steps == 4)
                    and all(len(row["sources"]) == 2 for row in case["steps"]),
                    key+" source coverage")
        prior = cases
    return dict(cases=len(prior), restarts=sum("restart" in case for case in prior.values()),
                intervals=sum(len(case["steps"]) for case in prior.values()))


def balanced(last):
    folder = SHEET.parent / "sheet-onset/balanced"
    archive = folder/"rows"
    manifest = json.loads((archive/"provenance.json").read_bytes())
    reports = {}
    for level in range(6, last+1, 6):
        release = folder/f"through-{level}.json"
        saved = json.loads(release.read_bytes())
        # Preserve the exact receipts available at the time of each decision.
        groups = {"bsh27p", "bsh27t"} | {f"bsh27r{i}" for i in range(6, level+1, 6)}
        subset = {k: v for k, v in manifest["runs"].items() if v["group"] in groups}
        raw = (json.dumps(dict(manifest, runs=subset), sort_keys=True, indent=2)+"\n").encode()
        require(len(subset) == 22+2*level and sha256(raw).hexdigest() == saved["manifest_sha256"],
                "balanced prefix manifest")
        with tempfile.TemporaryDirectory() as work:
            rows = Path(work)/"rows"
            rows.mkdir()
            (rows/"provenance.json").write_bytes(raw)
            (rows.parent/release.name).symlink_to(release)
            for key, job in subset.items():
                if job["group"].startswith("bsh27r"):
                    (rows/(key+".txt.gz")).symlink_to(archive/(key+".txt.gz"))
            command = [str(rows), "--through", str(level)]
            report = json.loads(run(folder, ["balanced.py", *command], int(not saved["passed"])))
            compare_record(report, saved, f"balanced {level}")
            ridges = json.loads(run(folder, ["ridges.py", *command]))
            compare_record(ridges, json.loads((folder/f"ridges-{level}.json").read_bytes()),
                           f"ridges {level}")
        current = [v for k, v in report["cases"].items() if k.endswith("-"+str(level))]
        require(report["through"] == level and len(current) == 12
                and len(report["baseline"]["failed_windows"]) == 22
                and all(len(history["stage_work"]["work"]) == level for history in current)
                and all(len(v) == 4*(level//6) for v in ridges["boundaries"].values())
                and (level == last or report["passed"]), "balanced stage or boundary coverage")
        reports[level] = dict(failed=report["failed_windows"], numerical=report["numerical"],
                              transport=report["transport"], passed=report["passed"])
    return reports


def strip_compatibility():
    folder = SHEET.parent / "sheet-onset/balanced/strip"
    saved = json.loads((folder/"compatibility.json").read_bytes())
    report = json.loads(run(folder, ["compatibility.py"], 1))
    compare_record(report, saved, "strip feasibility")
    keys = [f"g53-axis-{cap}-18" for cap in (256, 512)]
    frames = report["frames"]
    require(len(frames) == 12 and report["feasible"] is False
            and report["excluded_epochs"] == keys
            and [frames[key]["disjoint"] for key in keys] == [246, 289]
            and all(frames[key]["rms_excluded"] for key in keys), "strip exclusions")
    return dict(frames=len(frames), excluded=keys, feasible=False)


def square_launch():
    """Keep accepted REANA submissions separate from completed trajectories."""
    folder = SHEET.parent / "sheet-onset/balanced/square"
    raw = (folder/"launch-6.json").read_bytes()
    require(sha256(raw).hexdigest() == "2746ca9b1c84127eeec9a6fea09163ad6d643ca58f5d762455fe4705a403cb79",
            "changed square launch")
    launch = json.loads(raw)
    for path, key in (("PROTOCOL.md", "protocol"), ("../rows/provenance.json", "prior"),
                      ("../through-18.json", "report")):
        require(sha256((folder/path).read_bytes()).hexdigest() == launch[key], "square "+key)
    counts = {"first-controls": 8, "controls": 8, "rust-controls": 25}
    require(launch["controls"].keys() == counts.keys(), "square prerequisite inventory")
    for name, count in counts.items():
        source = (folder/name/"provenance.json").read_bytes()
        meta = json.loads(source)
        require(sha256(source).hexdigest() == launch["controls"][name] and len(meta["runs"]) == count,
                "square control manifest")
        require(all(r["return_code"] == int(name == "first-controls" and k == "receipt")
                    for k, r in meta["runs"].items()), "square control verdict")
        if name == "rust-controls":
            require(meta["revision"] == launch["revision"], "square Rust build")
    cases = {f"{g}-axis-{c}-6-{n}": [g, "axis", str(c), "6", str(n)]
             for g in ("g2", "g53") for c in (512, 1024) for n in (128, 192, 256)}
    require(cases.keys() == launch["runs"].keys(), "square launch inventory")
    for key, args in cases.items():
        job = launch["runs"][key]
        require(job["name"] == f"om26-sqf27r6-{key}.1" and job["inputs"] == {"solver": launch["binary"]}
                and job["args"] == ["timeout", "28800", "./solver", "square", *args]
                and job["threads"] == job["cpu"] == 1 and job["memory"] == "4Gi", key+" square launch")
    correction = (folder/"checkpoint-controls/provenance.json").read_bytes()
    checks = json.loads(correction)["runs"]
    require(sha256(correction).hexdigest() == "08d4d4820392034361dbecbc769a8e57449316894b645ff2ffc0a301019cb3f6"
            and sha256((folder/"CHECKPOINTS.md").read_bytes()).hexdigest()
            == "94a9e489e37bed8d2241d9d0dd9da51d37d3e55d955f3954302651a76f78649f"
            and len(checks) == 11 and all(v["return_code"] == 0 for v in checks.values()),
            "square cross-build checks")
    return dict(submitted=len(cases), through=6, controls=counts, checkpoint_controls=len(checks))


def material():
    folder = COSMOLOGY / "coupled-box/material"
    saved = json.loads((folder/"results.json").read_bytes())
    report = json.loads(run(folder, ["material.py", "rows"], int(not saved["passed"])))
    compare_record(report, saved, "material layers")
    require(report["accounting_pass"] and report["passed"] is report["physical_pass"]
            and len(report["cases"]) == 12 and len(report["grid_changes"]) == 8
            and len(report["clock_changes"]) == 9, "material refinement inventory")
    count = 0
    for key, row in report["cases"].items():
        steps = int(key.split("-")[-1])//192
        require(len(row["states"]) == steps+1 and len(row["steps"]) == steps, key+" material intervals")
        count += steps
    power = json.loads(run(folder, ["power.py", "rows"], int(not report["passed"])))
    compare_record(power, json.loads((folder/"power.json").read_bytes()), "initial power")
    require(power["material"]["physical_pass"] == report["passed"]
            and power["material"]["binary"] == report["binary"] and len(power["ledger_sha256"]) == 30
            and set(power["grids"]) == {"16", "32", "64"}, "unmatched initial powers")
    for n, grid in power["grids"].items():
        for name in ("drift", "linear"):
            require(len(grid[name]["matched"]["planes"]) == int(n)
                    and ("tail" in grid[name]) == (n == "16"), "gas flux estimates "+name+" "+n)
    support = json.loads(run(folder, ["support.py", "rows"]))
    compare_record(support, json.loads((folder/"support.json").read_bytes()), "layer supports")
    require(len(support["streams"]) == 12 and len(support["clocks"]) == 4
            and all(row["fixed_density_decreases"] and not row["original_density_decreases"]
                    for row in support["clocks"].values()), "density refinement directions")
    return dict(trajectories=len(report["cases"]), steps=count, passed=report["passed"],
                prior_ledgers=len(power["ledger_sha256"]), fixed_support_clocks=len(support["clocks"]))


def check_uniform_speed(case):
    """Derive the argmax separately on each Python version before comparison."""
    # The guide endpoint speed is 1.38e-18. math.hypot changed by one ulp
    # between CPython 3.9 and 3.12. An exact tie places the argmax at t=0.
    endpoints = case["endpoints"]
    errors = {}
    for i in (0, 32):
        state = endpoints[str(i)]
        native = state["row"]["max_speed"]
        errors[i] = abs(state["recovered"]["max_speed"] - native)
        require(errors[i] <= math.ulp(native), "uniform speed differs by more than one ulp")
    maximum = max(errors, key=errors.get)
    peak = case["maxima"]["replay_max_speed"]
    require(peak == dict(step=maximum, error=errors[maximum], limit=1e-12),
            "uniform replay maximum disagrees with endpoints")
    # The endpoint values and maximum error still go through compare_record.
    return dict(case, maxima=dict(case["maxima"], replay_max_speed=dict(peak, step=None)))


def compare_expansion(report, saved, label):
    def checked(data):
        return dict(data, cases=dict(data["cases"], guide=check_uniform_speed(data["cases"]["guide"])))
    compare_record(checked(report), checked(saved), label)


def joint_guide():
    folder = COSMOLOGY / "magnetic-expansion/joint"
    saved = json.loads((folder/"results.json").read_bytes())
    report = json.loads(run(folder, ["joint.py", "rows"], int(not saved["passed"])))
    compare_expansion(report, saved, "joint expansion")
    require(set(report["cases"]) == {"guide", "zero"} and report["passed"] is
            all(case["passed"] for case in report["cases"].values()), "expansion inventory")
    for key, case in report["cases"].items():
        require(len(case["intervals"]) == 32 and set(case["endpoints"]) == {"0", "32"} and
                [c["step"] for c in case["checkpoints"]] == list(range(16, 33)), key+" expansion")
    return dict(steps=64, checkpoint_pairs=34, passed=report["passed"])


def warm_growth():
    folder = COSMOLOGY / "magnetic-expansion/growth"
    previous = {}
    for level, count in (("null", 2), ("8", 6), ("16", 10)):
        saved = json.loads((folder/("through-"+level+".json")).read_bytes())
        report = json.loads(run(folder, ["growth.py", "rows", "--through", level]))
        compare_expansion(report, saved, "transverse compression "+level)
        cases = report["cases"]
        require(report["through"] == level and len(cases) == count and report["passed"]
                and all(cases[k] == v for k, v in previous.items()), "growth release order")
        for key in ("guide", "zero"):
            require(cases[key]["identical_physics"], "changed homogeneous records")
        previous = cases
    expected = {f"warm-{field}-{n}-{steps}" for field in ("guide", "zero")
                for n in (8, 16) for steps in (32, 64)}
    require(set(cases) == expected | {"guide", "zero"}, "warm box inventory")
    for key in expected:
        steps = int(key.split("-")[-1])
        case = cases[key]
        require(len(case["rows"]) == steps+1 and len(case["intervals"]) == steps
                and len(case["checkpoints"]) == steps//2+1 and not case["failures"], key+" boundaries")
    return dict(histories=len(expected), restarts=200, passed=report["passed"])


def extension():
    folder = SHEET.parent / "sheet-onset/extended"
    reports = {}
    for level in (6, 12, 18):
        saved = json.loads((folder/f"through-{level}.json").read_bytes())
        report = json.loads(run(folder, ["extended.py", "rows", "--through", str(level)],
                                int(not saved["passed"])))
        compare_record(report, saved, f"sheet extension {level}")
        current = [v for k, v in report["cases"].items() if k.endswith("-"+str(level))]
        require(report["through"] == level and len(report["cases"]) == level*2
                and len(current) == 12 and len(report["screens"]) == (level//6-1)*16
                and (report["transport"] is None) == (level < 18), "extended history inventory")
        for history in current:
            require(len(history["windows"]) == {6: 7, 12: 15, 18: 23}[level]
                    and len(history["legacy"]["checkpoints"]) == level//6
                    and history["fine_samples"] == 64*level+1
                    and history["thermal_samples"] == history["legacy"]["steps"]+1,
                    "sheet extension samples")
        reports[level] = dict(accepted=sum(r["legacy"]["steps"] for r in current),
                              failed=report["failed_windows"], coarse=report["failed_windows_16"],
                              numerical=report["numerical"], transport=report["transport"])
    failed = {f"{gas}-axis-{cap}-18/{span}" for cap in (256, 512) for gas, spans in (
        ("g2", ("15-16", "16-17", "17-18", "12-18")),
        ("g53", ("13-14", "14-15", "15-16", "16-17", "17-18", "12-18", "0-18")))
        for span in spans}
    require(reports[6]["numerical"] and reports[12]["numerical"] and not reports[18]["numerical"]
            and reports[18]["transport"] and not report["passed"] and report["failed_windows"] == sorted(failed),
            "radial energy failures or transport verdict changed")
    for rate in ("32", "64"):
        observed = {f"{name}/{span}" for name, history in report["cases"].items()
                    for span, window in history["windows"].items()
                    if abs(window["samples"][rate]["residual_over_cooling"]) >= .1}
        require(observed == failed, "changed radial energy comparison at "+rate)
    drift = json.loads(run(folder, ["drift.py"]))
    compare_record(drift, json.loads((folder/"drift.json").read_bytes()), "finite-window stress")
    require(drift["decision_sha256"] == sha256((folder/"through-18.json").read_bytes()).hexdigest()
            and drift["through"] == 18 and drift["numerical"] == reports[18]["numerical"]
            and drift["transport"] == reports[18]["transport"] and len(drift["rows"]) == 72,
            "finite-window stress inventory")
    reports[18]["drift_windows"] = len(drift["rows"])
    stages = folder / "stages"
    work = json.loads(run(stages, ["stages.py", "rows"]))
    compare_record(work, json.loads((stages/"results.json").read_bytes()), "radial stage work")
    attribution = json.loads(run(stages, ["attribution.py", "results.json"]))
    compare_record(attribution, json.loads((stages/"attribution.json").read_bytes()), "radial attribution")
    require(work["accounting_verified"] and not work["physical_passed"]
            and work["windows"] == 92 and work["failed_windows"] == sorted(failed)
            and set(attribution["failed_windows_over_cooling"]) == failed
            and not attribution["sensitivity_64_minus_32"]["decision_changed"]
            and not attribution["sensitivity_64_minus_32"]["largest_changed"]
            and attribution["counts"]["kind"] == {"unit": 16, "segment": 4, "prefix": 2}
            and attribution["counts"]["largest_by_rate"] ==
            {rate: {"riemann": 16, "blend": 6} for rate in ("16", "32", "64")}
            and all(len(set(c["checkpoints"])) == 3 and len(c["work"]) == 18
                    for c in work["cases"].values()), "radial stage replay")
    reports[18]["stage_windows"] = work["windows"]
    return reports


def cloud_pairs():
    folder = ROOT / "benchmarks/gravity/blob-surface/field"
    saved = json.loads((folder/"results.json").read_bytes())
    report = json.loads(run(folder, ["contrast.py", "rows"], int(not saved["passed"])))
    compare_record(report, saved, "spin and field")
    require(len(report["cases"]) == 16 and len(report["guide_minus_zero"]) == 8
            and len(report["gravity_minus_control"]) == 4 and len(report["reflection"]) == 8
            and report["passed"] == all(v["passed"] for v in report["reflection"].values()),
            "incomplete field pairs")
    return dict(pairs=8, interactions=4, passed=report["passed"])


def precursor(full):
    folder = COSMOLOGY / "coupled-box/material/precursor"
    releases = (1, 48, 98)
    level = releases[-1]
    result = json.loads((folder/f"through-{level}.json").read_bytes())
    # Long native replays integrate the spline between every pair of layers
    # at all 12 quadrature nodes and every recorded state.
    if full:
        actual = json.loads(run(folder, ["precursor.py", "rows", "--through", str(level)]))
        compare_record(actual, result, "material path quadrature")
    meta = json.loads((folder/"rows/provenance.json").read_bytes())
    require(result["passed"] and result["through"] == level and result["revision"] == meta["revision"]
            and result["binary"] == meta["binaries"]["sheet-force"], "pre-fold stage")
    for i, stop in enumerate(releases, 1):
        earlier = json.loads((folder/f"through-{stop}.json").read_bytes())
        names = {f"{'material' if end == 1 else 'precursor'}-{n}-{c}-{end}"
                 for n in (16, 32, 64) for c in (192, 384) for end in releases[:i]}
        subset = dict(result, through=stop)
        for key, count in (("cases", 6), ("grid_changes", 4), ("clock_changes", 3)):
            subset[key] = {k: v for k, v in result[key].items() if k in names}
            require(len(subset[key]) == count*i, "material time or space inventory")
        require(set(subset["cases"]) == names, "material prefix inventory")
        compare_record(subset, earlier, f"material precursor {stop}")
    for key, case in result["cases"].items():
        kind, n, clock, end = key.split("-")
        expected = int(clock)*int(end)//192
        job = meta["runs"][key]
        args = (["./solver", kind, n, clock] if kind == "material" else
                ["timeout", "1800", "./solver", kind, n, clock, end])
        require(job["args"] == args and job["inputs"] == {"solver": result["binary"]}
                and all(case[k] == job[k] for k in ("archived_sha256", "output_sha256"))
                and case["steps"] == expected and case["boundaries"] == expected+1
                and case["passed"] and case["extrema"]["max_abs_k_error"]["value"] <= 1e-10
                and case["extrema"]["thermal_error"]["value"] <= 1e-10
                and case["max_abs"]["mech_residual"] <= 1e-11
                and case["max_abs"]["work_chain"] <= 1e-11, key+" material identity")
    return dict(releases=list(releases), cases=len(result["cases"]), passed=result["passed"],
                paths_recomputed=full, intervals=sum(c["steps"] for c in result["cases"].values()))


def fixed_slabs():
    folder = COSMOLOGY / "coupled-box/material/precursor"
    names = {f"{policy}-{n}-{clock}" for n in (16, 32) for clock in (192, 384)
             for policy in ("drift", "linear")}
    reports = {}
    for level in (48, 98):
        prior = json.loads((folder/f"fixed-{level}.json").read_bytes())
        replay = json.loads(run(folder, ["fixed.py", "rows", "--through", str(level)]))
        compare_record(replay, prior, f"fixed slabs {level}")
        require(set(replay["cases"]) == names and replay["through"] == level
                and replay["material"]["precursor_passed"] and len(replay["historical"]["cases"]) == 12,
                "matched volumes")
        samples = {str(t) for t in (0, 48, 98) if t <= level}
        for key, case in replay["cases"].items():
            require(set(case["samples"]) == samples, key+" epochs")
            for epoch, record in case["samples"].items():
                require(record["step"] == int(epoch)*case["clock"]//192
                        and len(record["difference"]["slabs"]) == case["n"], key+" slabs")
        reports[level] = dict(pairs=len(names), epochs=len(samples))
    return reports


def collision():
    folder = COSMOLOGY / "coupled-box/material/collision"
    saved = json.loads((folder/"results.json").read_bytes())
    report = json.loads(run(folder, ["collision.py", "rows"]))
    compare_record(report, saved, "gas collision")
    expected = {f"collision-{n}-{rate}" for n in (64, 128, 256) for rate in (16, 32)}
    require(report["passed"] and set(report["cases"]) == expected
            and len(report["grid_changes"]) == 4 and len(report["clock_changes"]) == 3,
            "gas collision inventory")
    for key, case in report["cases"].items():
        balance, front = case["balance"], case["front"]
        require(balance["passed"] and balance["pairs"] == 33 and balance["frames"] == 66
                and balance["steps"] == case["n"]*case["rate"] and len(front["track"]) == 32
                and all(sum(front["counts"][side].values()) == 32 for side in ("left", "right")),
                key+" collision frames")
    return dict(cases=len(expected), steps=sum(v["steps"] for v in report["cases"].values()),
                checked_pairs=33*len(expected), passed=report["passed"])


def strain_collision():
    folder = COSMOLOGY / "coupled-box/material/collision/strain"
    saved = json.loads((folder/"stopped.json").read_bytes())
    report = json.loads(run(folder, ["stopped.py"], 1))
    compare_record(report, saved, "strain collision")
    stop = "collision-256-16"
    complete = {f"collision-{n}-{rate}" for n in (64, 128, 256) for rate in (16, 32)} - {stop}
    require(report["passed"] is False and set(report["cases"]) == complete
            and set(report["failed"]) == {stop} and len(report["comparisons"]) == 5,
            "strain collision inventory")
    failure = report["failed"][stop]
    require(failure["failed_step"] == 1258 and failure["completed_steps"] == 1257
            and failure["last_saved_frame"] == 1152 and failure["pairs"] == 10,
            "changed strain collision stop")
    return dict(passed=False, complete=len(complete), failed_step=failure["failed_step"],
                checked_pairs=33*len(complete)+failure["pairs"])


def stream(full):
    folder = COSMOLOGY / "coupled-box/material/crossing"
    releases = (98, 128)
    last = releases[-1]
    result = json.loads((folder/f"through-{last}.json").read_bytes())
    meta = json.loads((folder/"rows/provenance.json").read_bytes())
    require(result["passed"] and result["through"] == last
            and result["revision"] == meta["revision"] and result["binary"] == meta["binaries"]["sheet-force"],
            "crossing release")
    if full:
        actual = json.loads(run(folder, ["crossing.py", "rows", "--through", str(last)]))
        compare_record(actual, result, "material crossing")
    for i, stop in enumerate(releases, 1):
        earlier = json.loads((folder/f"through-{stop}.json").read_bytes())
        names = {f"stream-{n}-{c}-{end}" for n in (16, 32, 64)
                 for c in (192, 384) for end in releases[:i]}
        subset = dict(result, through=stop)
        for key, count in (("cases", 6), ("grid_changes", 4), ("clock_changes", 3)):
            subset[key] = {k: v for k, v in result[key].items() if k in names}
            require(len(subset[key]) == count*i, "crossing time or space inventory")
        require(set(subset["cases"]) == names, "crossing prefix inventory")
        compare_record(subset, earlier, f"material crossing {stop}")
    for key, case in result["cases"].items():
        _, n, clock, end = key.split("-")
        expected = int(clock)*int(end)//192
        job = meta["runs"][key]
        b, profile = case["balance"], case["profiles"]
        screen = profile["screen"]
        require(job["args"] == ["timeout", "1800", "./solver", "stream", n, clock, end]
                and job["inputs"] == {"solver": result["binary"]}
                and all(case[k] == job[k] for k in ("archived_sha256", "output_sha256"))
                and case["steps"] == b["steps"] == len(b["step_heat"]) == len(b["step_excess_internal"]) == expected
                and b["boundaries"] == expected+1 and b["passed"]
                and b["extrema"]["min_k"]["value"] >= 1-1e-10
                and b["extrema"]["min_ratio"]["value"] >= 1-1e-10
                and b["max_abs"]["mech_residual"] <= 1e-11 and b["max_abs"]["work_chain"] <= 1e-11,
                key+" coupled work")
        require(screen["frames"] == len(screen["track"]) == expected-profile["pre_fold"]["step"]
                and all(sum(screen["counts"][side].values()) == screen["frames"] for side in ("left", "right")),
                key+" pressure screen")
    jump = folder/"jump"
    checked = json.loads(run(jump, ["recheck.py", "--end", "128"]))
    compare_record(checked, json.loads((jump/"jump-128.json").read_bytes()), "joint entropy")
    require(len(checked["isolated"]["cases"]) == len(checked["expanding"]["cases"]) == 6
            and all(not row["simultaneous_steps"] for row in checked["expanding"]["cases"].values())
            and all(row["simultaneous_steps"][-1] == int(name.split("-")[1])*int(name.split("-")[2])
                    for name, row in checked["isolated"]["cases"].items()), "shock observations")
    stopped = json.loads((folder/"stopped.json").read_bytes())
    if full:
        actual = json.loads(run(folder, ["stopped.py"], 1))
        compare_record(actual, stopped, "incomplete material crossing")
    failed = "stream-64-192-192"
    require(stopped["passed"] is False and stopped["failed"] == failed and stopped["last_release"] == 128
            and stopped["prior_sha256"] == sha256((folder/"through-128.json").read_bytes()).hexdigest()
            and stopped["revision"] == result["revision"] and stopped["binary"] == result["binary"]
            and set(stopped["cases"]) == {f"stream-{n}-{c}-192" for n in (16,32,64) for c in (192,384)},
            "lost material stop")
    for key, record in stopped["cases"].items():
        job = meta["runs"][key]
        _, n, clock, end = key.split("-")
        expected = 172 if key == failed else int(clock)
        require(record["completed"] == (key != failed) and record["accepted"] == expected
                and record["balance"]["steps"] == expected and record["balance"]["boundaries"] == expected+1
                and job["args"] == ["timeout", "1800", "./solver", "stream", n, clock, end]
                and job["inputs"] == {"solver": stopped["binary"]}
                and all(record[k] == job[k] for k in ("return_code", "archived_sha256", "output_sha256")),
                key+" final group")
    pressure = folder/"iteration"
    review = json.loads(run(pressure, ["pressure_modes.py"]))
    compare_record(review, json.loads((pressure/"modes.json").read_bytes()), "pressure modes")
    require(review["stop_sha256"] == sha256((folder/"stopped.json").read_bytes()).hexdigest()
            and review["cases"].keys() == stopped["cases"].keys()
            and set(review["matched"]) == {"16", "32", "64"}, "pressure input")
    for key, case in review["cases"].items():
        old = stopped["cases"][key]
        require(case["completed"] == old["completed"] and case["output_sha256"] == old["output_sha256"]
                and len(case["rows"]) == old["accepted"]
                and all(row["step"] == j for j, row in enumerate(case["rows"], 1)), key+" pressure history")
    count = sum(len(v["rows"]) for v in review["cases"].values())
    require(count == 1708 and review["matched"]["64"]["coarse"]["step"] == 172
            and review["matched"]["64"]["fine"]["step"] == 344, "pressure endpoints")
    return dict(releases=list(releases), cases=len(result["cases"]), final_group_passed=stopped["passed"],
                pressure_steps=count,
                last_accepted=stopped["cases"][failed]["accepted"],
                paths_recomputed=full, intervals=sum(c["steps"] for c in result["cases"].values()))


def relaxed(full):
    folder = COSMOLOGY / "coupled-box/material/crossing/relaxed"
    meta = json.loads((folder/"rows/provenance.json").read_bytes())
    old = json.loads((folder.parent/"rows/provenance.json").read_bytes())
    saved = json.loads((folder/"through-192.json").read_bytes())
    require(saved["revision"] == meta["revision"] and saved["binary"] == meta["binaries"]["sheet-force"]
            and saved["binary"] != old["binaries"]["sheet-force"] and saved["passed"]
            and saved["through"] == 192 and not saved["original_passed"], "solver comparison release")
    if full:
        actual = json.loads(run(folder, ["relaxed.py", "rows", "--through", "192"]))
        compare_record(actual, saved, "relaxed iteration")
    names = {f"relaxed-64-{clock}-{end}" for clock in (192, 384) for end in (128, 192)}
    require(saved["cases"].keys() == names and set(saved["clock_changes"]) == {"128", "192"},
            "relaxed inventory")
    subset = dict(saved, through=128, original_passed=True,
                  cases={k: v for k, v in saved["cases"].items() if k.endswith("-128")},
                  clock_changes={"128": saved["clock_changes"]["128"]})
    compare_record(subset, json.loads((folder/"through-128.json").read_bytes()), "first relaxed release")
    for key, case in saved["cases"].items():
        job = meta["runs"][key]
        _, n, clock, end = key.split("-")
        count = int(clock)*int(end)//192
        common = 172 if key == "relaxed-64-192-192" else count
        original = old["runs"][key.replace("relaxed-", "stream-")]
        require(job["args"] == ["timeout", "1800", "./solver", "relaxed", n, clock, end]
                and job["inputs"] == {"solver": saved["binary"]} and case["passed"]
                and all(case[k] == job[k] for k in ("archived_sha256", "output_sha256"))
                and case["old_sha256"] == original["output_sha256"]
                and (case["prefix_sha256"] is None) == (end == "128")
                and case["balance"]["passed"] and case["balance"]["steps"] == case["steps"] == count
                and case["comparison"]["last_step"] == common
                and case["comparison"]["boundaries"] == common+1
                and case["old"]["epochs"] == case["new"]["epochs"][:common],
                key+" clock and common boundaries")
        for label, size in (("old", common), ("new", count)):
            history = case[label]
            require(history["steps"] == len(history["iterations"]) == len(history["residuals"])
                    == len(history["epochs"]) == size and history["completed"] == (size == count)
                    and (history["error"] is None) == (size == count)
                    and all(1 <= i <= 32 for i in history["iterations"])
                    and all(0 <= r <= 5e-13 for r in history["residuals"]), key+" "+label+" iteration")
    jump = json.loads(run(folder, ["entropy.py"]))
    compare_record(jump, json.loads((folder/"entropy.json").read_bytes()), "relaxed jump")
    require(jump["end"] == 192 and jump["cases"].keys() == {k for k in names if k.endswith("-192")}
            and all(row["frames"] == len(row["measurements"]) == saved["cases"][k]["profiles"]["screen"]["frames"]
                    for k, row in jump["cases"].items()), "relaxed entropy inventory")
    return dict(releases=[128, 192], paths_recomputed=full, original_final_group_passed=saved["original_passed"],
                intervals=sum(c["steps"] for c in saved["cases"].values()),
                shared_steps=sum(c["comparison"]["last_step"] for c in saved["cases"].values()),
                joint_overlap={k: len(v["simultaneous_steps"]) for k, v in jump["cases"].items()})


def refined(full):
    folder = COSMOLOGY / "coupled-box/material/crossing/refine"
    meta = json.loads((folder/"rows/provenance.json").read_bytes())
    earlier = None
    inputs = set()
    intervals = 0
    for end in (98, 128, 192):
        body = (folder/f"through-{end}.json").read_bytes()
        report = json.loads(body)
        if full:
            actual = json.loads(run(folder, ["refine.py", "rows", "--through", str(end)]))
            compare_record(actual, report, "refined material")
        modes = ("smooth", "relaxed") if end == 98 else ("relaxed",)
        names = {f"refine-{mode}-128-{clock}-{end}" for clock in (384, 768) for mode in modes}
        require(report["cases"].keys() == names and report["passed"] and report["through"] == end
                and report["prior_sha256"] == earlier and report["revision"] == meta["revision"]
                and report["binary"] == meta["binaries"]["sheet-force"], "refinement release")
        earlier = sha256(body).hexdigest()
        for key in names:
            _, mode, n, clock, label = key.split("-")
            case, job = report["cases"][key], meta["runs"][key]
            count = int(clock)*end//192
            inputs.add(case["initial_sha256"])
            require(job["args"] == ["timeout", "1800", "./solver", "refine", mode, n, clock, label]
                    and job["inputs"] == {"solver": report["binary"]} and case["passed"]
                    and all(case[k] == job[k] for k in ("archived_sha256", "output_sha256"))
                    and case["steps"] == count and case["boundaries"] == count+1
                    and case["scalar_crosscheck_max"] <= 1e-11
                    and len(case["iterations"]) == count and max(case["iterations"]) <= 32
                    and len(case["undamped_residual"]) == count
                    and max(case["undamped_residual"]) <= 5e-13, key+" material history")
            if mode == "relaxed":
                screen = case["profiles"]["screen"]
                require(len(screen["track"]) == screen["frames"]
                        and all(sum(d.values()) == screen["frames"] for d in screen["counts"].values()),
                        key+" material flanks")
            intervals += count
    require(len(inputs) == 1, "refined initial states differ")
    fixed = json.loads(run(folder, ["widths.py", "rows", "--through", "192"]))
    compare_record(fixed, json.loads((folder/"widths.json").read_bytes()), "fixed gas intervals")
    require(len(fixed["rows"]) == 376 and len(fixed["inputs"]) == 9
            and fixed["reports_sha256"]["192"] == earlier, "fixed interval coverage")
    for side in ("left", "right"):
        summary = fixed["summaries"]["192"][side]
        for clock in (384, 768):
            change = summary["paired"][f"{clock}_eos_minus_coarse"]
            require(change["count"] == 36 and change["minimum"] > 0, "fixed physical support")
    return dict(intervals=intervals, paths_recomputed=full,
                simultaneous={k: len(v["profiles"]["screen"]["simultaneous_steps"])
                              for k, v in report["cases"].items()})


def isolated_gravity():
    base = ROOT / "benchmarks/gravity"
    initial = base / "collapse-initial"
    static = json.loads(run(initial, ["replay.py"]))
    compare_record(static, json.loads((initial/"results.json").read_bytes()), "cloud projection")
    require(static["passed"] and len(static["cases"]) == 9, "cloud preflight")
    folder = base / "blob-surface/isolated"
    pair = json.loads(run(folder, ["pairs.py", "rows"]))
    compare_record(pair, json.loads((folder/"results.json").read_bytes()), "isolated force and work")
    require(pair["passed"] and len(pair["cases"]) == 16 and len(pair["reflection"]) == 8,
            "isolated spin inventory")
    errors = {}
    for mode in ("kinetic", "face"):
        errors[mode] = max(v["energy"]["max_abs_defect"] for k, v in pair["cases"].items()
                           if k.startswith(mode+"-"))
    require(errors["face"] < 1e-10 < errors["kinetic"], "isolated energy comparison")
    for n in (8, 16):
        steps = pair["cases"][f"face-guide-plus-{n}"]["thermal"]["step_changes"]
        require(len(steps) == 32 and max(steps) < 0, "missing magnetic entropy loss")
    bounds = json.loads(run(folder/"entropy", ["bounds.py"]))
    expected = {key for key in pair["cases"] if key.startswith("face-")}
    require(len(bounds) == 8 and set(bounds) == expected, "face split inventory")
    for key, summary in bounds.items():
        counts = {"excluded": 32} if key.endswith("-8") else {"excluded": 23, "feasible": 9}
        require(summary["negative_thermal_steps"] == summary["negative_entropy_steps"] == 32
                and summary["kick"] == {"excluded": 32} and summary["step"] == counts,
                key+" fixed-transfer entropy limits")
    radial = base / "collapse-radial"
    record = json.loads(run(radial, ["radial.py", "rows", "--through", "125"], 1))
    compare_record(record, json.loads((radial/"through-125.json").read_bytes()), "radial convergence")
    require(len(record["cases"]) == 18 and record["engineering_passed"] and not record["passed"]
            and record["usable"] == dict.fromkeys(("0.1", "0.05", "0.025"), False)
            and all(grid[1]["profiles_ok"] and not grid[1]["front_ok"] for grid in record["grid"].values()),
            "radial profile and shock comparisons")
    fine = radial / "finer"
    refined_cloud = json.loads(run(fine, ["finer.py", "rows", "--through", "125"]))
    compare_record(refined_cloud, json.loads((fine/"through-125.json").read_bytes()), "radial doubling")
    offsets = refined_cloud["paired"]["grid"]["locations"]
    require(len(refined_cloud["cases"]) == 5 and refined_cloud["passed"]
            and [offsets[str(t)]["signed_change"] for t in (75, 80, 85)] == [-1/1024, 0., -1/1024]
            and offsets["80"]["face_fraction"] > .005, "front sampling scale")
    folder = radial/"resolution"
    saved = json.loads((folder/"through-125.json").read_bytes())
    report = json.loads(run(folder, ["resolution.py", "rows", "--through", "125"],
                            int(not saved["passed"])))
    compare_record(report, saved, "front resolution")
    require(len(report["cases"]) == 5 and report["engineering_passed"]
            and report["passed"] and report["three_time"] and report["middle_only"]
            and set(report["paired"]) == {"grid", "step", "domain", "ambient"}
            and all(set(pair["locations"]) == {"75", "80", "85"}
                    for pair in report["paired"].values()), "front resolution inventory")
    for kind, comparison in report["paired"].items():
        rows = comparison["locations"]
        shifts = [rows[t]["signed_fine_faces"] for t in ("75", "80", "85")]
        require(shifts == ([0, 0, -1] if kind == "grid" else [0, 0, 0])
                and all(row["passed"] and max(row["face_fraction"], row["radius_change"]) < .005
                        for row in rows.values()), kind+" three-epoch shock comparison")
    return dict(projections=9, histories=16, energy_errors=errors, radial_usable=record["usable"],
                entropy_excluded=sum(row["step"]["excluded"] for row in bounds.values()),
                fine_discrete_comparison=refined_cloud["passed"],
                middle_only_2048=report["middle_only"], three_time_2048=report["three_time"])


def live_sites(recompute):
    folder = COSMOLOGY / "volume-expansion/sites"
    saved = json.loads((folder/"results.json").read_bytes())
    report = json.loads(run(folder, ["compare_sites.py", "rows", "--through", "expanding"]))
    compare_record(report, saved, "live quadrature")
    require(report["engineering_passed"] and report["sampling_passed"]
            and set(report["regimes"]) == {"static", "expanding"},
            "missing quadrature regime")
    variants = {f"{policy}-{level}" for policy in ("fresh", "retained") for level in range(3)}
    for regime, data in report["regimes"].items():
        require(len(data["cases"]) == 7, regime+" site case inventory")
        for key, case in data["cases"].items():
            option = key.removeprefix(regime+"-")
            choices = variants if option == "integrated-0" else {option}
            require(len(case["kicks"]) == 8 and all(set(k["samples"]) == choices for k in case["kicks"])
                    and set(case["impulse_bounds"]) == choices and "restart" in case["trajectory"],
                    key+" kick inventory")
    stored = json.loads((folder/"split.json").read_bytes())
    split = json.loads(run(folder, ["split.py", "rows"])) if recompute else stored
    compare_record(split, stored, "site force split")
    require(split["arithmetic_passed"] and split["manifest"] == report["manifest"]
            and split["binary"] == report["binary"]
            and split["original_sampling_passed"] is report["sampling_passed"]
            and set(split["cases"]) == {k for d in report["regimes"].values() for k in d["cases"]}
            and sum(len(r["variants"]) for rows in split["cases"].values() for r in rows) == 120,
            "unmatched gas force comparison")
    return dict(histories=14, kicks=112, sampling_passed=report["sampling_passed"],
                split_passed=split["arithmetic_passed"], recomputed_fft=recompute)


def magnetic_screen():
    folder = COSMOLOGY / "magnetic-expansion/screen"
    report = json.loads(run(folder, ["compare.py", "rows"]))
    saved = json.loads((folder/"results.json").read_bytes())
    share = report["corrected_bias_32"]["signed_share"]["scale"]
    require(report["manifest"] == saved["manifest"] and report["solver"] == saved["solver"]
            and len(report["cases"]) == 3 and report["legacy"] == saved["legacy"]
            and report["legacy"]["original_ladder"] == [True, False]
            and math.isclose(share, saved["corrected_bias_32"]["signed_share"]["scale"],
                             rel_tol=0., abs_tol=1e-10), "magnetic strip response")
    paired = folder.parent / "extent"
    initial = json.loads(run(paired, ["initial.py", "rows"]))
    compare_record(initial, json.loads((paired/"initial.json").read_bytes()), "paired initial rates")
    saved = json.loads((paired/"results.json").read_bytes())
    waves = json.loads(run(paired, ["extent.py", "rows"], int(not saved["passed"])))
    compare_record(waves, saved, "paired expanding waves")
    require(initial["manifest"] == waves["manifest"] and initial["revision"] == waves["revision"]
            and len(initial["cases"]) == 3 and not waves["volume"]["passed"]
            and sum("historical_rows_exact" in c for c in waves["volume"]["cases"].values()) == 7
            and all(len(waves[m]["cases"]) == 9 and len(waves[m]["clock_changes"]) == 4
                    for m in ("volume", "extent")), "paired strip and clock inventory")
    live = paired/"live"
    saved = json.loads((live/"results.json").read_bytes())
    native = json.loads(run(live, ["live.py", "rows"], int(not saved["passed"])))
    compare_record(native, saved, "live magnetic source")
    require(native["reset"]["manifest"] == waves["manifest"]
            and native["counts"] == dict(histories=9, sources=6, waves=8, steps=544, resumed_steps=272)
            and all(c["intervals"] == 2*c["resumed_steps"] for c in native["cases"].values())
            and native["passed"] == (not native["failed"]), "live magnetic source receipts")
    return dict(strips=3, scale_share=share, paired_histories=18, extent_passed=waves["passed"],
                live_passed=native["passed"], resumed_steps=native["counts"]["resumed_steps"])


def volume(recompute):
    folder = COSMOLOGY / "volume-expansion"
    data = reproduce(folder, ["review.py", "rows", "--through", "expanding"], "expanding.json", True)
    work = json.loads(run(folder, ["work.py", "rows"]))
    manifest = sha256((folder/"rows/provenance.json").read_bytes()).hexdigest()
    require(len(data["cases"]) == 8 and sum(len(r["states"]) for r in data["cases"].values()) == 32
            and sum("restart" in r for r in data["cases"].values()) == 2, "volume inventory")
    for name in ("work", "assignment", "shape"):
        stored = json.loads((folder/(name+".json")).read_bytes())
        report = work if name == "work" else (
            json.loads(run(folder, [name+".py", "rows"])) if recompute else stored)
        require(report["manifest"] == stored["manifest"] == manifest
                and report["revision"] == stored["revision"] == data["revision"]
                and report["arithmetic_passed"] and stored["arithmetic_passed"]
                and report["cases"].keys() == stored["cases"].keys() == data["cases"].keys(),
                name+" volume inputs and checks")
        for key, case in report["cases"].items():
            saved = stored["cases"][key]
            require(len(case["steps"]) == len(data["cases"][key]["steps"])
                    and case["signed"].keys() == saved["signed"].keys()
                    and all(math.isclose(x, saved["signed"][k], rel_tol=0., abs_tol=1e-14)
                            for k, x in case["signed"].items()), key+" "+name+" work terms")
    for prefix in ("static", "expanding"):
        coarse, fine = (work["cases"][prefix+"-offset-30-"+n]["signed"] for n in ("2", "4"))
        require(fine["gas_work"] > 0 > fine["face"] and
                .999 < fine["defect"]/coarse["defect"] < 1., prefix+" work discrepancy")
    return dict(histories=8, restarts=2, boundaries=32, recomputed_fft=recompute)


def softening():
    """Audit the stored trajectory report. Native replay is separate."""
    folder = COSMOLOGY / "nonlinear-clock/softening/trajectories"
    data = json.loads((folder/"results.json").read_bytes())
    jobs = json.loads((folder/"rows/provenance.json").read_bytes())
    expected = {f"eps{eps}-s{count}" for eps in ("005", "010", "020") for count in (62, 123)}
    require(set(jobs["runs"]) == expected and set(data["endpoints"]) == expected | {"refined"}
            and data["passed"] and len(data["checks"]) == 16 and all(data["checks"].values()),
            "softening inventory")
    for key in expected:
        receipt = json.loads((folder/"rows"/(key+".txt")).read_bytes())
        require(receipt["case"] == key and receipt["initial"] == data["source"]
                and receipt["binary"] == data["binary"] == jobs["binaries"]["cosmology-box"]
                and receipt["files"]["particles-0001.csv"] == data["endpoints"][key],
                f"{key}: changed initial state, binary or endpoint")
    require(set(data["clock"]) == {"eps005", "eps010", "eps020"}
            and data["limits"] == dict(position_rms_over_softening=0.00207873,
                                       relative_velocity_rms=0.0005504), "missing clock or changed limits")
    for eps, row in data["clock"].items():
        require(row["candidate"] == eps+"-s62" and row["reference"] == eps+"-s123"
                and all(row[name] <= limit for name, limit in data["limits"].items())
                and len(row["bands"]) == 4 and all(b["passed"] for b in row["bands"])
                and row["groups"]["added_pairs"] == row["groups"]["lost_pairs"] == 0,
                f"{eps}: changed clock decision")
    for pair, added, lost in [("eps005_minus_eps010", 67, 0), ("eps010_minus_eps020", 0, 637)]:
        for count in ("62", "123"):
            result = data["response"][pair][count]
            groups = result["groups"]
            require((groups["added_pairs"], groups["lost_pairs"]) == (added, lost)
                    and len(result["bands"]) == 4
                    and all(b["diagnostic"] and b["passed"] is None for b in result["bands"])
                    and result["required_bins"] == {k: {"candidate": n, "reference": n}
                                                     for k, n in [("128", 51), ("256", 33)]},
                    f"{pair}: changed softening comparison")
    return {"endpoints_checked": len(expected), "clock_comparisons": len(data["clock"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--volume-fft", action="store_true",
                        help="also recompute the volume work from PM fields using NumPy")
    parser.add_argument("--material-paths", action="store_true",
                        help="also integrate both force quadratures on every material step")
    args = parser.parse_args()
    print(json.dumps(dict(receipts=verify(), sheet=sheet(), matched=matched(), particle_clocks=particle_clocks(),
                          heating=heating(),
                          diagnostics=diagnostics(), entropy=entropy(), rotation=rotation(),
                          stage_limits=limits(), softening_report=softening(), dyadic=dyadic(),
                          trace=trace(), magnetic_screen=magnetic_screen(), volume=volume(args.volume_fft),
                          live_sites=live_sites(args.volume_fft), moving_magnetic=moving_magnetic(),
                          cadence=cadence(), volume_adjoint=volume_adjoint(),
                          archived_profiles=archived_profiles(args.volume_fft),
                          softening_launch=softening_launch(args.volume_fft),
                          gas_blast=gas_blast("16", args.volume_fft),
                          paired_material=paired_material(192, args.material_paths),
                          material=material(), joint_guide=joint_guide(), warm_growth=warm_growth(),
                          precursor=precursor(args.material_paths), fixed_slabs=fixed_slabs(),
                          tube_faces=tube_faces(), induction=induction(64),
                          rectangular=rectangular("32"), tube_launch=tube_launch(),
                          extension=extension(), balanced=balanced(18), strip=strip_compatibility(),
                          square_launch=square_launch(), collision=collision(), strain_collision=strain_collision(),
                          material_budget=material_budget(),
                          stream=stream(args.material_paths), relaxed=relaxed(args.material_paths),
                          refined=refined(args.material_paths), cloud_pairs=cloud_pairs(),
                          isolated_gravity=isolated_gravity()), indent=2))
