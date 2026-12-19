"""Rebuild the manuscript tables from archived evidence. Python 3.10+ and stdlib."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

from history import EVENTS, ROOT, SNAPSHOT, inputs, reduce_history, require

HERE = Path(__file__).resolve().parent
REF = ROOT / "tests/reference"
WAVE = ROOT / "docs/galaxy/results/m2c_spatial/04013e0b2e"
PAIR = REF / "isolated_merger/40499f827a"
HISTORY_SHA = "4c88455385678b4c652dc08dbe4189f6bb26d8e3a4e07d0213c385ad704b4f7e"
sys.path.insert(0, str(ROOT / "benchmarks/m3/restart"))
import replay  # noqa: E402


def read(path):
    return json.loads(path.read_bytes())


def activity(history):
    canonical = json.dumps(history, indent=2, sort_keys=True) + "\n"
    require(hashlib.sha256(canonical.encode()).hexdigest() == HISTORY_SHA, "history digest")
    require(history["snapshot"] == SNAPSHOT, "wrong revision")
    totals = [sum(col) for col in zip(*history["daily"].values())]
    require(totals == [2657, 292, 465], "activity inventory")
    rows = ["| Intervention (UTC) | Hours per side | Reachable | Merges | First parent |",
            "| --- | ---: | ---: | ---: | ---: |"]
    for timestamp, (kind, _) in EVENTS.items():
        for h in ("12", "24", "48"):
            cells = history["windows"][timestamp][h]
            counts = " | ".join(f"{before} → {after}" for before, after in cells)
            rows.append(f"| {kind}, {timestamp} | {h} | {counts} |")
    return "\n".join(rows)


def scope(m1, static):
    expected = dict(profile="bulk-frame-heun-quadratic-v1", accelerated_projection=False,
                    projection_screening=1.0, riemann_solver="hlld-pressure",
                    potential_limiter="smooth-extrema", trial_step_fraction=None)
    require(m1["decision"] == "accepted" and m1["configuration"] == expected
            and m1["scope"]["processes"] == 1 and not m1["binary_default_changed"]
            and not m1["deforming_3d_gravity_ISM_merger_accepted"], "M1 scope")
    record = m1["requirements_satisfied"]
    camp = record["registered_campaign"]
    reductions = record["independent_reductions"]
    counts = (camp["cases"], camp["phase_checks"], record["actual_inputs"]["total"],
              reductions["boost_pairs"], reductions["spatial_ladders"])
    require(camp["all_seven_phases_passed"] and reductions["all_registered_gates_passed"]
            and counts == (214, 58, 238, 99, 8), "M1 inventory")
    geometry, pairs = static["gates"]["G02"], static["gates"]["G04"]
    require(static["decision"] == "accepted" and static["scope"]["implementation"] == "HalfSpaceOracle3"
            and (geometry["largest_cells"], geometry["largest_shared_faces"],
                 geometry["independent_geometry_metrics"]) == (512, 4063, 11)
            and (pairs["independent_comparisons"], pairs["registered_pairs"], pairs["strict_passes"],
                 pairs["strict_failures_with_certified_zero_area_contacts"]) == (252, 240, 231, 9),
            "M2a scope")


def helix(summary, cases):
    require(summary["source"] == "04013e0b2e6baed912fa4bee774a0800461540dc", "wave source")
    rows = ["| Planes per axis | Steps | Relative L1 (%) | Half-step L1 (%) | Adjacent order |",
            "| ---: | ---: | ---: | ---: | ---: |"]
    errors = []
    for n, level in zip((8, 16, 32), summary["levels"], strict=True):
        require((level["planes"], level["cells"]) == (n, n**3), "level")
        values = []
        for steps, run in zip((2*n, 4*n), level["runs"], strict=True):
            raw = cases[f"p04013e-n{n}-s{steps}"]
            metrics = raw["metrics"]
            require((metrics["n"], metrics["steps"], raw["native"]) == (n, steps, run["uuid"])
                    and run["steps"] == steps and metrics["checks_pass"]
                    and metrics["relative_l1"] == run["relative_l1"], "wave run")
            value = metrics["relative_l1"]["final"]
            require(math.isfinite(value) and value > 0, "relative error")
            values.append(value)
        adjacent = f"{math.log2(errors[-1]/values[0]):.3f}" if errors else "—"
        rows.append(f"| {n} | {2*n} | {values[0]*100:.5f} | {values[1]*100:.5f} | {adjacent} |")
        errors.append(values[0])
    # Least squares in log space at three equally spaced log resolutions.
    order = math.log2(errors[0]/errors[2])/2
    require(errors == summary["final"]["errors"] and summary["final_field_spatial_gate_pass"]
            and math.isclose(order, summary["final"]["order"], rel_tol=1e-12)
            and order >= 1.8 and errors[-1] <= 0.1, "convergence gate")
    return "\n".join(rows) + f"\n\nFitted order over the three primary resolutions was {order:.3f}."


def encounter(first, last):
    a, b = first["frame_sha256"], last["frame_sha256"]
    require((len(a), len(b), first["steps"], last["replayed_step"]) == (386, 116, 3850, 3850)
            and a[-1] == b[0] and len(set(a+b)) == 501
            and all(re.fullmatch("[0-9a-f]{64}", s) for s in a+b), "encounter frame seam")
    require((first["cores"], last["ranks"], last["threads"], last["cores"]) == (96, 2, 24, 48),
            "encounter layouts")


def restart(records):
    layouts = [(8, 2, 96, 1), (96, 1, 8, 2)]
    rows = ["| Prefix | Resume | Replay | Three wall times (s) | Median wall (s) | Restore (s) | Received (MiB) |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: |"]
    for ranks, workers, prior, team in layouts:
        for mode, label in (("old", "Serial per rank"), ("collective", "Distributed")):
            keys = [f"{mode}{ranks}-{i}" for i in (1, 2, 3)]
            require(all(k in records for k in keys), "missing restart replicate")
            wall, restore, mib = [[records[k][field] for k in keys]
                                  for field in ("wall", "restart", "traffic")]
            require(all(0 < b < a and math.isfinite(a) for a, b in zip(wall, restore)), "timings")
            trials = ", ".join(f"{v:.3f}" for v in wall)
            rows.append(f"| {prior} × {team} | {ranks} × {workers} | {label} | {trials} | "
                        f"{median(wall):.3f} | {median(restore):.3f} | {median(mib)/2**20:.2f} |")
    return "\n".join(rows)


def tables(history):
    scope(read(REF / "m1_final_acceptance/acceptance.json"),
          read(REF / "m2a_static_geometry/acceptance.json"))
    encounter(read(PAIR / "review.json"), read(PAIR / "continuation.json"))
    receipt = read(WAVE / "reduction.json")["receipt"]["outputs"]["summary.json"]
    raw = (WAVE / "summary.json").read_bytes()
    require(len(raw) == receipt["bytes"] and hashlib.sha256(raw).hexdigest() == receipt["sha256"],
            "wave reduction receipt")
    return {
        "activity": activity(history),
        "helix": helix(json.loads(raw), read(WAVE / "results.json")["cases"]),
        "restart": restart(replay.verify()),
    }


def check_abstract(document, table):
    # Derive the headline from the same labelled rows used in the paper.
    medians = {}
    for line in table.splitlines()[2:]:
        _, resume, mode, _, wall, _, _ = line.strip("|").split(" | ")
        if resume == "96 × 1":
            medians[mode] = float(wall)
    headline = (f"from {medians['Serial per rank']:.2f} to {medians['Distributed']:.2f} "
                "seconds at a fixed 96 MPI ranks")
    require(headline in document.split("## 1.")[0], "abstract restart comparison")


def check_table(document, name, table):
    mark = f"<!-- {name} -->"
    parts = document.split(mark)
    require(len(parts) == 3 and parts[1] == "\n" + table + "\n", f"stale {name} table")


def verify(history):
    article = (HERE / "AI_NATIVE_METHODS_DRAFT.md").read_text(encoding="utf-8")
    companion = (ROOT / "paper/AI_ASSISTED_DEVELOPMENT_DRAFT.md").read_text(encoding="utf-8")
    report = tables(history)
    check_abstract(article, report["restart"])
    for key, table in report.items():
        check_table(companion if key == "activity" else article, key, table)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-git", action="store_true", help="also recount a complete Git history")
    args = parser.parse_args()
    saved = read(HERE / "history.json")
    if args.from_git:
        require(reduce_history(**inputs()) == saved, "Git history differs from archive")
    verify(saved)
    print("Verified activity, acceptance records, helix, encounter digest lists and MPI replay tables.")
