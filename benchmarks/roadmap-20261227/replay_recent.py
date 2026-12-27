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


if __name__ == "__main__":
    print(json.dumps(dict(receipts=verify(), sheet=sheet(), matched=matched(), heating=heating(),
                          diagnostics=diagnostics(), entropy=entropy(), rotation=rotation()), indent=2))
