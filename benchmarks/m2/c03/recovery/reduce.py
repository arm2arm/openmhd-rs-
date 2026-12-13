"""Read-only reduction of Cartesian HLLD REANA receipts and native bit streams.

This reader accepts only the experimental schema. Its physical checks use
the registered C03 readers for the common stage and endpoint rows.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[2]
sys.path[:0] = [str(p) for p in (HERE, HERE / "athena", HERE.parent / "alfven",
                                  HERE.parent / "advection", ROOT / "scripts", ROOT / "reana")]

from c03_run import canonical_index, final_cells, frozen_row, initial_cells
from compact_diagnostics import ladder_trend, magnetic_error
from f02_targets import intervals
from review_c03_boost import compare, scales, GROUPS, LOOP_FIELD
from review_c03_campaign import FREEZE, MARGIN, DIVERGENCE
from review_c03_projected_initial import ADVECTION, MOTIONS, projected_model, load_targets
from review_initial import require, number, LOCAL_LIMIT
from stitch_segments import PhysicalReview, read_stage, read_snapshot

PROFILES = {
    "--cartesian-drift-hlld-v1": "openmhd-c03-projected-initial-cartesian-drift-hlld-evolution-v1",
    "--cartesian-centered-hlld-v1": "openmhd-c03-projected-initial-cartesian-centered-hlld-evolution-v1",
    "--cartesian-slip-hlld-v1": "openmhd-c03-projected-initial-cartesian-slip-hlld-evolution-v1",
    "--cartesian-guide-hlld-v1": "openmhd-c03-projected-initial-cartesian-guide-hlld-evolution-v1",
    "--cartesian-resolved-hlld-v1": "openmhd-c03-projected-initial-cartesian-resolved-hlld-evolution-v1",
    "--cartesian-cold-hlld-v1": "openmhd-c03-projected-initial-cartesian-cold-hlld-evolution-v1",
    "--cartesian-adaptive-hlld-v1": "openmhd-c03-projected-initial-cartesian-adaptive-hlld-evolution-v1",
    "--cartesian-mass-frame-v1": "openmhd-c03-projected-initial-cartesian-mass-frame-evolution-v1",
}


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 ** 2), b""):
            result.update(chunk)
    return result.hexdigest()


def unpack(src, dst):
    sha = hashlib.sha256()
    with gzip.open(src, "rb") as stream, dst.open("xb") as out:
        for chunk in iter(lambda: stream.read(1024 ** 2), b""):
            out.write(chunk)
            sha.update(chunk)
    return sha.hexdigest()


def outputs(folder):
    state = folder / "state"
    rec = read(state / "result.json")
    terminal = read(state / "terminal.json")
    require(terminal["id"] == rec["uuid"] and terminal["status"] == "finished",
            "unique successful REANA workflow")
    spec = read(folder / "spec.json")
    inputs = read(state / "inputs.json")
    workflow = read(folder / "stage/reana.yaml")
    hashes = dict(spec["inputs"], **{"reana.yaml": spec["workflow_sha256"]})
    require(inputs["uuid"] == rec["uuid"] and rec["inputs"] == digest(state / "inputs.json")
            and rec["spec"] == spec["workflow_sha256"] == digest(folder / "stage/reana.yaml")
            and hashes.keys() == inputs["files"].keys()
            and set(workflow["outputs"]["files"]) == rec["outputs"].keys(), "complete workflow pin inventory")
    for path, pin in inputs["files"].items():
        local = folder / "stage" / path
        require(digest(local) == pin["sha256"] == hashes[path]
                and local.stat().st_size == pin["bytes"], "REANA input digest and size")
    for path, pin in rec["outputs"].items():
        require(digest(state / "outputs" / path) == pin["sha256"], "downloaded REANA output digest")
    return state / "outputs", rec["uuid"]


def build_info(folder):
    out, uid = outputs(folder)
    meta = read(out / "outputs/build.json")
    require(meta["passed"] and meta["runtime"] == digest(out / "outputs/runtime.json")
            and meta["snapshot"] == digest(folder / "stage/snapshot.json")
            and meta["source"] == read(folder / "stage/snapshot.json")["source_revision"]
            and len(meta["commands"]) >= 5
            and all(cmd["status"] == 0 and cmd["sha"] == digest(out / f"outputs/log{i}.txt")
                    for i, cmd in enumerate(meta["commands"])), "REANA build and checks")
    packed = out / "outputs/vortex.gz"
    require(digest(packed) == meta["compressed"] and hashlib.sha256(gzip.decompress(
        packed.read_bytes())).hexdigest() == meta["binary_sha256"], "compressed and native program")
    return dict(parent=uid, source=meta["source"], binary_sha256=meta["binary_sha256"])


def read_physics(folder, case, targets, physical=None):
    """Use the original projected initializer, measured scales and physical limits."""
    if physical is None:
        physical = PhysicalReview(folder / "initial.txt", case, targets)
    n = case["n"]
    cap = case["end"] / case["cap_count"]
    with (folder / "stitched.txt").open("rb") as stream:
        header = [PROFILES[case["flag"]], case["fixture"], str(n), str(case["threads"]), case["motion"],
                  str(case["cap_count"]), case["targets"]]
        require(stream.readline() == (" ".join(header) + "\n").encode(), "adaptive evolution identity")
        row = stream.readline().split()
        require(row[0] == b"EVOLUTION" and len(row) == 16, "evolution model")
        end, declared_cap, *model = map(number, row[1:])
        require((end, declared_cap) == (case["end"], cap), "registered end and cap")
        physical.header(model)
        step, time = 0, 0.
        while time < end:
            step += 1
            old = read_stage(stream.readline, case, step, b"predictor", time, cap, physical)
            new = read_stage(stream.readline, case, step, b"corrector", time, cap, physical)
            require(old == new, "matching predictor and corrector clocks")
            time = new[1]
        read_snapshot(stream.readline, n**3, step, end, physical, dimensionless=True)
        require(not stream.read(1), "no unreviewed trailing records")
    return physical.result(step)


def field_divergence(cells, field, time, shift, n):
    """Report where the registered limited-face diagnostic is large, with no new gate."""
    from compact_field import profile, center, AMPLITUDE
    from stitch_segments import DIVERGENCE_FLOOR
    radius, _, axes = profile(field)
    origin = np.array(center(time), dtype=np.float64) - shift
    position = np.array([v["position"] for v in cells.values()])
    displacement = position - origin
    nearest = np.maximum(0., np.abs(displacement - np.rint(displacement)) - 0.5 / n)
    exterior = np.sum(nearest[:, axes]**2, axis=1) > float(radius)**2
    volume = np.array([v["volume"] for v in cells.values()])
    strength = np.linalg.norm([v["magnetic"] for v in cells.values()], axis=1)
    div = np.array([v["divergence"][2] for v in cells.values()])
    scale = np.cbrt(3. * volume / (4. * np.pi))
    normalized = scale * div / (strength + DIVERGENCE_FLOOR * float(AMPLITUDE))
    result = {}
    for key, mask in (("all", np.ones(len(volume), dtype=bool)), ("intersects_support", ~exterior),
                      ("outside_support", exterior)):
        weight = volume[mask]
        result[key] = dict(cells=int(mask.sum()), volume=float(weight.sum()),
                           magnetic_energy=float(0.5 * (weight @ strength[mask]**2)),
                           div_b_squared_integral=float(weight @ div[mask]**2),
                           normalized_squared_integral=float(weight @ normalized[mask]**2))
    return result


def field_error(folder, case):
    n, motion = case["n"], case["motion"]
    cells, time = final_cells(folder, n)
    require(time == case["end"] == 1., "one crossing")
    field = ADVECTION[case["fixture"]]
    magnetic, volumes = np.empty((n**3, 3)), np.empty(n**3)
    for owner, cell in cells.items():
        i = canonical_index(owner, n)
        center = [(k + .5) / n for k in (i % n, i // n % n, i // n**2)]
        require(cell["position"] == center and cell["winding"] == (0, 0, 0)
                and abs(cell["volume"] * n**3 - 1.) <= LOCAL_LIMIT, "Cartesian endpoint in its own chart")
        magnetic[i], volumes[i] = cell["magnetic"], cell["volume"]
    lo, hi, info = intervals(field, n, time, MOTIONS[motion][0])
    return dict(error=magnetic_error(magnetic, lo, hi, volumes), evaluator=info,
                face_limited=field_divergence(cells, field, time, MOTIONS[motion][0], n))


def review(folder, work, build, prereq=None):
    out, uid = outputs(folder)
    run = read(out / "run.json")
    spec = read(folder / "stage/case.json")
    require(all(run[k] == v for k, v in spec.items()) and all(run[k] == v for k, v in build.items())
            and run["flag"] in PROFILES and folder.name == run["name"], "case and binary identity")
    if prereq is not None:
        from prerequisites import ARCHIVE, unpacked
        require(run["libm"] == prereq["libm_sha256"] == unpacked(folder / "stage/runtime.gz")
                and unpacked(folder / "stage/driver.gz") == build["binary_sha256"]
                and run["flag"] == prereq["flag"], "same control driver, method and libm")
        if run["fixture"] in ADVECTION:
            with tarfile.open(ARCHIVE) as archive:
                ref = json.load(archive.extractfile(f'phase0-1/runs/{run["matrix"]}/case.json'))
            require(ref["targets"] == run["targets"], "registered F02 midpoint bytes")
    case = {k: run[k] for k in ("fixture", "n", "threads", "motion", "end", "cap_count", "targets")}
    case.update(flag=run["flag"], audit=False, profile="projected-initial-v1", program_sha256=build["binary_sha256"])
    n, fixture, motion = case["n"], case["fixture"], case["motion"]
    if run["matrix"] is not None:
        require(frozen_row(case)["id"] == run["matrix"], "original matrix parameters")
    else:
        require(fixture in DIVERGENCE and (n == 8 and motion in ("fixed", "rigid-rest")
                or n in (16, 32) and motion == "rigid-rest") and case["end"] == projected_model(fixture)[1]
                and case["cap_count"] == n * (16 if fixture == "periodic-blast-v1" else 96),
                "extra diagnostic identity")
    report = dict(uuid=uid, case=spec, commands=run["commands"], passed=False)
    require(run["commands"], "initialization was attempted")
    target_args = ["--targets", "targets.txt"] if fixture in ADVECTION else []
    common = [fixture, str(n), str(case["threads"]), motion]
    expected = [["--projected-initial-v1", *target_args, "initial", *common],
                ["--projected-initial-v1", run["flag"], *target_args, "evolve", *common,
                 str(case["end"]), str(case["cap_count"])]]
    if "segment_steps" in run:
        expected[1] = None
        report["segments"] = run.get("segments", [])
    for i, command in enumerate(run["commands"]):
        name, local = (("initial", "initial"), ("trace", "stitched"))[i]
        require(command["args"] == expected[i] and command["stdout"] ==
                unpack(out / f"{name}.gz", work / f"{local}.txt"), "exact arguments and native digest")
        if command["code"]:
            report["error"] = command["stderr"]
            if i:
                with (work / "stitched.txt").open("rb") as stream:
                    report["last_recorded_corrector"] = max((int(row.split()[1]) for row in stream
                        if row.startswith(b"STAGE ") and row.split()[2] == b"corrector"), default=0)
            return report
    require(len(run["commands"]) == 2, "completed initialization and evolution")
    if "segment_steps" in run:
        from segments import verify_list
        verify_list(run, report["segments"], work / "stitched.txt")
    targets = None
    if fixture in ADVECTION:
        path = work / "targets.txt"
        unpack(folder / "stage/target.gz", path)
        targets = load_targets(path, fixture, n)
        require(targets["label"] == case["targets"], "recomputed input enclosure")
    else:
        require(case["targets"] == "-", "no reference input to the shock solver")
    physical = read_physics(work, case, targets)
    report.update(physical=physical, passed=physical["passed"])
    if fixture in ADVECTION and motion in ("fixed", "rigid-rest"):
        report["transport"] = field_error(work, case)
        integral = report["transport"]["face_limited"]["all"]["normalized_squared_integral"]
        rms = physical["endpoint"]["dimensionless_divergence_rms"]["face_limited"]
        require(abs(integral - physical["endpoint"]["volume"] * rms**2) <= 1e-12,
                "same limited-face statistic as the registered reader")
    if n == 32 and fixture in DIVERGENCE:
        report["margin_passed"] = physical["stages"]["minimum_cfl_to_dt"] >= MARGIN
        report["passed"] &= report["margin_passed"]
    if n == 64:
        div = physical["endpoint"]["dimensionless_divergence_rms"]
        report["divergence_passed"] = div["face_limited"] <= DIVERGENCE[fixture]
        report["passed"] &= report["divergence_passed"]
        report["accuracy_required"] = True
    return report


def accuracy(work, case, ct_root):
    """Use the original remapper and independently authenticated CT tables."""
    import subprocess
    from review_c03_fields import analyze
    from review_c03_campaign import extract_snapshot, sha256_pin

    registration = read(HERE / "reference_accuracy_v1.json")
    fixture = case["fixture"]
    inputs, snapshot = work / "inputs", work / "snapshot.txt"
    extract_snapshot(work / "stitched.txt", snapshot)
    subprocess.run([sys.executable, "-B", HERE / "voronoi_cartesian_remap.py", snapshot,
                    work / "initial.txt", "64", "16", inputs], check=True)
    files = {f: sha256_pin(inputs / f) for f in ("remap.json", "grid.npz")}
    cycles = {}
    for row in registration["fixtures"][fixture]["spatial"]:
        n = row["n"]
        name = f"ct-n{n}.tab.gz"
        table = (ct_root / fixture / name).resolve(strict=True)
        require(sha256_pin(table) == row["compressed_table"], "original CT file")
        (inputs / name).symlink_to(table)
        files[name], cycles[str(n)] = row["compressed_table"], row["cycle"]
    origin = dict(fixture=fixture, time=case["end"], comparison_n=16, ct_levels=[32, 64, 128],
                  ct_cycles=cycles, files=files)
    return analyze(inputs, origin, accuracy_registration=registration)


def boost(base, pair, case):
    fixture, motion = case["fixture"], case["motion"]
    gamma, end, field_scale, *_ = projected_model(fixture)
    velocity = MOTIONS[motion][0]
    old = initial_cells(base, 16)
    scale = scales(old, gamma, field_scale)
    start = compare(old, initial_cells(pair, 16), 0., velocity, scale)
    (a, t), (b, u) = final_cells(base, 16), final_cells(pair, 16)
    require(t == u == end, "common boost endpoint")
    finish = compare(a, b, t, velocity, scale)
    gated = ("magnetic",) if fixture == LOOP_FIELD else GROUPS
    limit = FREEZE["limits"]["boost"]["limits"][fixture]
    high = max(snapshot["measures"][name]["maximum"] for snapshot in (start, finish) for name in gated)
    return dict(maximum=high, limit=limit, snapshots=[start, finish], groups=gated,
                passed=start["geometry_passed"] and finish["geometry_passed"] and high <= limit)


def campaign(root, ct_root):
    prereq = None
    if (root / "compatible").exists():
        from prerequisites import verify
        prereq = verify(root)
        require(prereq["passed"], "verified wave outputs, baseline controls and restarts")
    build = build_info(root / "hl-new") if prereq is None else prereq["build"]
    reports, boosts, ladders, work = {}, {}, {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for folder in sorted(root.glob("rec-*")):
            if not (folder / "state/result.json").is_file():
                continue
            stage = Path(tmp) / folder.name
            stage.mkdir()
            report = review(folder, stage, build, prereq)
            case = report["case"]
            key = case["fixture"], case["n"], case["motion"]
            require(key not in work, "one case per fixture, resolution and frame")
            work[key] = (stage, report)
            if report.get("accuracy_required"):
                require(ct_root is not None, "64-cubed review needs the CT archive")
                report["measurement"] = accuracy(stage, case, ct_root)
                report["passed"] &= report["measurement"]["reference_accuracy"]["passed"]
            reports[folder.name] = report
        require(len({v["uuid"] for v in reports.values()}) == len(reports), "distinct REANA cases")
        for (fixture, n, motion), (stage, report) in work.items():
            if n != 16 or not motion.startswith("boost-") or (fixture, 16, "fixed") not in work:
                continue
            base, original = work[fixture, 16, "fixed"]
            if report["passed"] and original["passed"]:
                require(original["case"]["targets"] == report["case"]["targets"], "matched target")
                boosts[report["case"]["name"]] = boost(base, stage, report["case"])
        for fixture, field in ADVECTION.items():
            for motion in ("fixed", "rigid-rest"):
                rows = [work.get((fixture, n, motion), (None, {}))[1] for n in (8, 16, 32)]
                if all("transport" in row for row in rows):
                    errors = [row["transport"]["error"] for row in rows]
                    ladders[f"{field}-{motion}"] = dict(ladder_trend(errors, field), errors=errors)
    require(len({v["case"]["flag"] for v in reports.values()}) <= 1, "one flux profile per campaign")
    required = {row["id"] for row in FREEZE["matrix"]}
    staging = {row["id"] for row in FREEZE["matrix"] if row["role"] != "accuracy"}
    present = {v["case"]["matrix"] for v in reports.values() if v["case"]["matrix"]}
    complete = required == present
    selected = False
    from selection import check, RECORDS
    if prereq is not None and prereq["flag"] in RECORDS:
        selection = check(prereq)
        require(len(staging) == selection["stage_rows"]
                and len(required - staging) == selection["accuracy_rows"], "frozen matrix size")
        require(all(v["case"].get("segment_steps") == selection["segment_steps"]
                    for v in reports.values() if v["case"]["n"] == 64), "selected accuracy schedule")
        selected = True
    stage_passed = (selected and staging <= present and len(boosts) == 8 and len(ladders) == 4
                    and all(v["passed"] for group in (boosts, ladders) for v in group.values())
                    and all(v["passed"] for v in reports.values() if v["case"]["n"] < 64))
    passed = complete and stage_passed and all(v["passed"] for v in reports.values())
    return dict(schema="openmhd-c03-cartesian-recovery-v1", build=build, cases=reports,
                prerequisites=prereq, selected=selected, pending=sorted(required - present), staging_passed=stage_passed,
                boosts=boosts, ladders=ladders, complete=complete, passed=passed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("--ct-root", type=Path)
    args = parser.parse_args()
    print(json.dumps(campaign(args.campaign, args.ct_root), indent=2, allow_nan=False))
