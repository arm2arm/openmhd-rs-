"""Reduce one C03 campaign phase against the frozen gates and stop rules.

    review_c03_campaign.py phase1 CAMPAIGN
    review_c03_campaign.py phase2 CAMPAIGN CT_ROOT CT_LIST

Phase 1 records every row's stitched physical review, the 32^3 staging
margins, the boost comparisons and the F02 ladders, and decides which 64^3
fixtures may start: a staging margin below 1.25 stops all of Phase 2, and a
failed physical check stops the runs that depend on it. Phase 2 remaps each
64^3 endpoint to the common 16^3 grid, applies the registered CT accuracy
limits and the frozen divergence limit. Failures are results, recorded as
such; nothing is rerun or relaxed. CT_LIST lines are
``fixture n cycle relative/path`` under CT_ROOT. Run with
``benchmarks/m2/c03``, ``benchmarks/m2/alfven``, ``benchmarks/m2/advection``,
``scripts`` and ``reana`` on ``PYTHONPATH``.
"""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from review_initial import require


HERE = Path(__file__).resolve().parent
FREEZE = json.loads((HERE / "freeze_v1.json").read_bytes())
MARGIN = FREEZE["configuration"]["timestep"]["minimum_cfl_to_dt_margin"]
DIVERGENCE = FREEZE["limits"]["divergence"]["limits"]
TAGS = {"periodic-blast-v1": "blast", "periodic-orszag-tang-v1": "vortex"}


def load(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    with Path(path).open("w") as stream:
        json.dump(value, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def run_status(runs, row):
    folder = runs / row["id"]
    stitched = folder / "stitched.json"
    failures = sorted(folder.glob("*-failure.json"))
    segments = sorted(folder.glob("seg-*.json"))
    if stitched.exists():
        report = load(stitched)
        stages = report["physical"]["stages"]
        return dict(id=row["id"], state="finished", physical_passed=report["physical"]["passed"],
                    steps=report["accepted_steps"], capped_steps=stages["capped_steps"],
                    final_shorter_step=stages["final_shorter_step"],
                    minimum_cfl_to_dt=stages["minimum_cfl_to_dt"], minimum_density=stages["minimum_density"],
                    minimum_pressure=stages["minimum_pressure"],
                    maximum_budget_error=stages["maximum_budget_error"],
                    maximum_mean_error=stages["maximum_mean_error"], maximum_gcl_error=stages["maximum_gcl_error"],
                    maximum_projection_residual=stages["maximum_projection_residual"],
                    endpoint=report["physical"]["endpoint"], trace_sha256=report["sha256"])
    if failures:
        return dict(id=row["id"], state="failed_check", physical_passed=False, check=load(failures[-1])["check"])
    if segments and load(segments[-1])["returncode"] != 0:
        record = load(segments[-1])
        return dict(id=row["id"], state="failed_segment", physical_passed=False,
                    returncode=record["returncode"], stderr_tail=(folder / f"seg-{record['index']:03d}.err")
                    .read_bytes()[-600:].decode("utf8", "replace"))
    return dict(id=row["id"], state="incomplete", physical_passed=False)


def reviewer(script, *args, output):
    """Run one frozen reviewer afresh; its exit status only reports its own verdict."""
    Path(output).unlink(missing_ok=True)
    result = subprocess.run([sys.executable, "-B", str(HERE / script), *map(str, args)], capture_output=True)
    if Path(output).exists() and result.returncode in (0, 1):
        return load(output)
    return dict(passed=False, error=result.stderr.decode("utf8", "replace")[-1200:])


def phase1(campaign):
    runs, out = campaign / "runs", campaign / "reviews"
    out.mkdir(exist_ok=True)
    rows = [row for row in FREEZE["matrix"] if row["role"] != "accuracy"]
    status = {row["id"]: run_status(runs, row) for row in rows}
    staging = {}
    for tag in ("blast", "vortex"):
        row = status[f"{tag}-n32-fixed"]
        margin = row.get("minimum_cfl_to_dt")
        staging[tag] = dict(minimum_cfl_to_dt=margin, physical_passed=row["physical_passed"],
                            margin_passed=margin is not None and margin >= MARGIN)
    boosts = {}
    for row in rows:
        if row["role"] != "boost":
            continue
        base = row["id"].rsplit("-boost-", 1)[0] + "-fixed"
        target = out / f"boost-{row['id']}.json"
        if status[base]["state"] == "finished" and status[row["id"]]["state"] == "finished":
            boosts[row["id"]] = reviewer("review_c03_boost.py", runs / base, runs / row["id"], target, output=target)
        else:
            boosts[row["id"]] = dict(passed=False, error="base or boosted run did not finish")
    ladders = {}
    for field in ("sphere", "tube_z"):
        for motion, tag in (("fixed", "fixed"), ("rigid-rest", "rigid")):
            ids = [f"advection-{field}-n{n}-{tag}" for n in (8, 16, 32)]
            target = out / f"ladder-{field}-{tag}.json"
            if all(status[i]["state"] == "finished" for i in ids):
                ladders[f"{field}-{tag}"] = reviewer("review_c03_advection.py", field, motion, target,
                                                     *(runs / i for i in ids), output=target)
            else:
                ladders[f"{field}-{tag}"] = dict(passed=False, error="a ladder run did not finish")
    margins_ok = all(s["margin_passed"] for s in staging.values())
    go = {}
    for fixture, tag in TAGS.items():
        dependencies = [f"{tag}-n16-fixed", f"{tag}-n32-fixed"]
        go[tag] = margins_ok and all(status[i]["physical_passed"] for i in dependencies)
    summary = dict(schema="openmhd-c03-phase1-review-v1", margin_limit=MARGIN, runs=status, staging=staging,
                   boosts={k: dict(passed=v.get("passed"), maximum=v.get("maximum_gated_L1_over_scale"),
                                   limit=v.get("limit"), error=v.get("error")) for k, v in boosts.items()},
                   ladders={k: dict(passed=v.get("passed"), trend=v.get("trend"), error=v.get("error"))
                            for k, v in ladders.items()},
                   all_physical_passed=all(s["physical_passed"] for s in status.values()),
                   staging_margins_passed=margins_ok, phase2_may_start=go)
    write(out / "phase1.json", summary)
    print(json.dumps(dict(staging=staging, phase2_may_start=go, all_physical_passed=summary["all_physical_passed"],
                          failed=[k for k, v in status.items() if v["state"] not in ("finished", "incomplete")
                                  or (v["state"] == "finished" and not v["physical_passed"])],
                          incomplete=[k for k, v in status.items() if v["state"] == "incomplete"],
                          boosts={k: v["passed"] for k, v in summary["boosts"].items()},
                          ladders={k: v["passed"] for k, v in summary["ladders"].items()}), sort_keys=True))


def sha256_pin(path):
    body = Path(path).read_bytes()
    return dict(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())


def extract_snapshot(trace, output):
    with trace.open("rb") as source, output.open("xb") as sink:
        inside = False
        for line in source:
            if line.startswith(b"C03_SNAPSHOT "):
                require(not inside, "one endpoint snapshot")
                inside = True
            if inside:
                sink.write(line)
                if line.startswith(b"END_SNAPSHOT "):
                    inside = False
    require(output.stat().st_size > 0 and not inside, "complete endpoint snapshot")


def phase2(campaign, ct_root, ct_list):
    runs, out = campaign / "runs", campaign / "reviews"
    out.mkdir(exist_ok=True)
    tables = {}
    for line in Path(ct_list).read_text().splitlines():
        fixture, n, cycle, relative = line.split()
        tables[fixture, int(n)] = (int(cycle), ct_root / relative)
    results = {}
    for row in (row for row in FREEZE["matrix"] if row["role"] == "accuracy"):
        status = run_status(runs, row)
        entry = dict(run=status)
        if status["state"] == "finished":
            fixture = row["fixture"]
            divergence = status["endpoint"]["dimensionless_divergence_rms"]
            entry["divergence"] = dict(face_limited=divergence["face_limited"], reported=divergence,
                                       limit=DIVERGENCE[fixture],
                                       passed=divergence["face_limited"] <= DIVERGENCE[fixture])
            work = out / f"accuracy-{row['id']}"
            work.mkdir(exist_ok=True)
            snapshot = work / "snapshot.txt"
            if not snapshot.exists():
                extract_snapshot(runs / row["id"] / "stitched.txt", snapshot)
            inputs = work / "inputs"
            if not inputs.exists():
                # Build the inputs aside and rename them, so a failure leaves nothing to reuse.
                staging = work / "inputs.partial"
                if staging.exists():
                    shutil.rmtree(staging)
                remap = subprocess.run([sys.executable, "-B", str(HERE / "voronoi_cartesian_remap.py"),
                                        str(snapshot), str(runs / row["id"] / "initial.txt"), str(row["n"]), "16",
                                        str(staging)], capture_output=True)
                if remap.returncode != 0:
                    entry["accuracy"] = dict(passed=False, error=remap.stderr.decode("utf8", "replace")[-1200:])
                    entry["accuracy_passed"] = entry["passed"] = False
                    results[row["id"]] = entry
                    continue
                levels = [32, 64, 128]
                files = {name: sha256_pin(staging / name) for name in ("remap.json", "grid.npz")}
                cycles = {}
                for n in levels:
                    cycle, path = tables[fixture, n]
                    (staging / f"ct-n{n}.tab.gz").symlink_to(path)
                    files[f"ct-n{n}.tab.gz"] = sha256_pin(path)
                    cycles[str(n)] = cycle
                write(staging / "case.json", dict(fixture=fixture, time=float(row["end_time"]), comparison_n=16,
                                                  ct_levels=levels, ct_cycles=cycles, files=files))
                staging.rename(inputs)
            target = work / "accuracy.json"
            if target.exists():
                target.unlink()
            entry["accuracy"] = reviewer("review_c03_fields.py", inputs, target, "--reference-accuracy",
                                         "--midplanes", output=target)
            snapshot.unlink()
            accuracy = entry["accuracy"].get("reference_accuracy", {})
            entry["accuracy_passed"] = accuracy.get("passed", False)
        entry["passed"] = (status["physical_passed"] and entry.get("divergence", {}).get("passed", False)
                           and entry.get("accuracy_passed", False))
        results[row["id"]] = entry
    summary = dict(schema="openmhd-c03-phase2-review-v1", rows={
        key: dict(state=value["run"]["state"], physical_passed=value["run"]["physical_passed"],
                  minimum_cfl_to_dt=value["run"].get("minimum_cfl_to_dt"),
                  minimum_pressure=value["run"].get("minimum_pressure"),
                  divergence=value.get("divergence"), accuracy_passed=value.get("accuracy_passed"),
                  passed=value["passed"],
                  accuracy=value.get("accuracy", {}).get("reference_accuracy"),
                  error=value.get("accuracy", {}).get("error"))
        for key, value in results.items()})
    write(out / "phase2.json", summary)
    print(json.dumps({key: dict(state=v["state"], physical=v["physical_passed"],
                                divergence=(v["divergence"] or {}).get("passed"), accuracy=v["accuracy_passed"])
                      for key, v in summary["rows"].items()}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("phase", choices=("phase1", "phase2"))
    parser.add_argument("campaign", type=Path)
    parser.add_argument("ct_root", type=Path, nargs="?")
    parser.add_argument("ct_list", type=Path, nargs="?")
    args = parser.parse_args()
    if args.phase == "phase1":
        phase1(args.campaign.resolve())
    else:
        require(args.ct_root is not None and args.ct_list is not None, "phase2 needs CT_ROOT and CT_LIST")
        phase2(args.campaign.resolve(), args.ct_root.resolve(), args.ct_list)


if __name__ == "__main__":
    main()
