#!/usr/bin/env python3
"""Replay shortlisted physical decisions, including the registered failed comparisons."""

import json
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
    return {"matched_bands_32_and_64": counts, "early_controls": len(starts)}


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
    print(json.dumps(dict(receipts=verify(), sheet=sheet(), matched=matched(), heating=heating(),
                          diagnostics=diagnostics(), entropy=entropy(), rotation=rotation(),
                          stage_limits=limits(), softening_report=softening()), indent=2))
