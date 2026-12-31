#!/usr/bin/env python3
"""Verify the 16³ joint seam histories and compare 7/16 with one half."""
import gzip
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
JOINT = HERE.parent
STENCIL = JOINT.parent / "stencil"
PROJECTED = HERE.parent.parent
sys.path.insert(0, str(JOINT))
sys.path.insert(0, str(STENCIL))
import compare_joint as coarse
import measure
from measure import LIMIT, audit, check, iso, require, specific

FRACTIONS = (0.4375, 0.5)
SEEDS = ("guide", "zero")
SPINS = ("plus", "minus")
SOURCE = "a4e353b1080e93a8e654f400f0004aa543da8a09"
SOLVER = "0894fae629df6ee3aa08f977c2b4c28042f270f1398ef76c61ce7b76dd8b238a"


def key(seed, spin, fraction):
    k = round(fraction * 16)
    require(k in (7, 8) and k / 16 == fraction, "fine fraction")
    return f"fine-joint-{seed}-{spin}-t{k}"


def verify_row(row, seed, spin, fraction, n=16):
    require(row["name"] == f"joint-{seed}-{spin}", "row identity")
    if row["accepted"] == 0:
        require(row.get("failed") and "steps" not in row, "empty failure record")
        return dict(complete=False, accepted=0, failed=row["failed"], fraction=fraction)
    require(row["fraction"] == fraction and row["accepted"] == len(row["steps"])
            and 0 < row["accepted"] <= 32, "accepted inventory")
    complete = row["accepted"] == 32 and row["code"] == 0 and not row["failed"] and row["passed"]
    require(complete or row["accepted"] < 32, "unexpected complete failure")
    prior = json.loads(gzip.decompress(
        (STENCIL / "rows" / f"stencil-{seed}-{spin}-16.json.gz").read_bytes()))
    require(row["initial_sha256"] == prior["initial_sha256"]
            and row["initial_hydro_sha256"] == prior["initial_hydro_sha256"]
            and max(row["max_initial_pressure_error"],
                    row["max_initial_integral_error"]) < 1e-14, "initial state")
    if not complete:
        require(row["failed"], "missing failure reason")
        return dict(complete=False, accepted=row["accepted"], failed=row["failed"],
                    last_step=len(row["steps"]), fraction=fraction)
    require(not iso.energy_failures("face", row["energy"])
            and row["max_cell_step_residual"] < LIMIT
            and row["gravity"]["exact_pairs"] == n**3*(n**3-1)//2
            and row["gravity"]["epsilon"] == 1/16
            and all(v < LIMIT for k, v in row["gravity"].items() if k.startswith("max_"))
            and row["parity"]["max_mean_drift"] < LIMIT, "work or direct force")
    require(all(v < LIMIT for region in row["regions"].values()
                for k in ("max_step_residual", "cumulative_residual")
                for v in region[k].values()), "subvolume")
    steps = row["steps"]
    records = check.records(row["trace"], True)
    require(len(records) == len(steps) == 32, "trace")
    for s, logged in zip(steps, records):
        require(s["need"] > LIMIT and s["capacity"] - s["need"] == s["min_margin"] > LIMIT
                and s["factor"] == logged[2] and s["factor"] > 0
                and abs(s["need"] - logged[0]) < LIMIT
                and abs(s["capacity"] - logged[1]) < LIMIT
                and 0 <= s["witness_error"] < LIMIT and 0 <= s["work_error"] < LIMIT
                and s["raw_impulse"] > 0 and min(s["correction"], s["seam_mass"]) >= 0
                and min(s[k] for k in ("actual_opening", "actual_closing")) >= 0
                and min(s[k] for k in ("raw_opening", "raw_closing")) > 0
                and 0 <= s["contacts"] <= 3*n*n, "step correction")
    thermal, failed = audit.verdict(steps, row["thermal"]["entropy"])
    require(not failed and all(row["thermal"][k] == v for k, v in thermal.items())
            and min(row["thermal"]["min_density"], row["thermal"]["min_pressure"],
                    row["measured"]["min_density"], row["measured"]["min_pressure"]) > 0,
            "thermodynamic checks")
    def total(name):
        return math.fsum(s[name] for s in steps)
    raw = total("raw_opening") + total("raw_closing")
    actual = total("actual_opening") + total("actual_closing")
    distortion = total("correction") / total("raw_impulse")
    require(distortion == row["impulse_distortion"], "impulse accounting")
    budget = specific.decompose(row["regions"]["core"])
    require(budget == row["budget"], "angular budget")
    return dict(
        complete=True, accepted=32, fraction=fraction,
        opening=total("actual_opening"), closing=total("actual_closing"), total=actual,
        raw_opening=total("raw_opening"), raw_closing=total("raw_closing"),
        raw_total=raw, ratio=math.sqrt(actual/raw),
        opening_ratio=math.sqrt(total("actual_opening") / total("raw_opening")),
        closing_ratio=math.sqrt(total("actual_closing") / total("raw_closing")),
        impulse_distortion=distortion, contacts=sum(s["contacts"] for s in steps),
        factor_range=[min(s["factor"] for s in steps), max(s["factor"] for s in steps)],
        min_margin=min(s["min_margin"] for s in steps),
        max_witness_error=max(s["witness_error"] for s in steps),
        max_work_error=max(s["work_error"] for s in steps),
        max_opening_error=math.sqrt(max(s["actual_opening"] for s in steps)),
        peak_contrast=max(row["density_ratio"]),
        min_density=row["measured"]["min_density"],
        min_pressure=row["measured"]["min_pressure"],
        core=row["core"], budget=budget,
        seam_mass=total("seam_mass"), thermal=thermal,
        divergence={k: row["measured"][k] for k in iso.field.DIV},
    )


def review():
    manifest = json.loads((HERE / "runs.json").read_text())
    require(manifest["source"] == SOURCE and manifest["driver"] == SOURCE, "source")
    require(manifest["solver_sha256"] == SOLVER, "solver digest")
    require(manifest["protocol_sha256"] == coarse.digest(HERE / "PROTOCOL.md"), "protocol")
    expected_pre = {
        "build.json": coarse.digest(JOINT / "build.json"),
        "parent_paired.json.gz": coarse.digest(JOINT / "paired.json.gz"),
        "parent_protocol.md": coarse.digest(JOINT / "PROTOCOL.md"),
        "parent_reader.json": coarse.digest(JOINT / "reader.json"),
        "parent_rust.json": coarse.digest(JOINT / "rust.json"),
    }
    require(manifest["preflight"] == expected_pre, "preflight")
    require(coarse.digest(JOINT / "PROTOCOL.md")
            == json.loads((JOINT / "runs.json").read_text())["protocol_sha256"],
            "parent protocol")
    parent = json.loads(gzip.decompress((JOINT / "paired.json.gz").read_bytes()))
    require(coarse.review() == parent, "parent study")
    expected_inputs = coarse.inputs()
    jobs = manifest["runs"]
    keys = [key(seed, spin, fraction) for fraction in FRACTIONS
            for seed in SEEDS for spin in SPINS]
    require(set(jobs) == set(keys), "history inventory")
    table = {}
    for fraction in FRACTIONS:
        for seed in SEEDS:
            for spin in SPINS:
                k = key(seed, spin, fraction)
                job = jobs[k]
                raw = gzip.decompress((HERE / "rows" / (k + ".json.gz")).read_bytes())
                coarse.packet(job, raw, "6Gi")
                args = ["python3", "-B", "measure.py", "joint", seed, spin, "16", repr(fraction)]
                require(job["args"] == args
                        and job["command_sha256"] == coarse.command_hash(args), "history command")
                require(job["inputs"] == dict(expected_inputs, solver=SOLVER), "history inputs")
                row = json.loads(raw)
                table.setdefault(f"{fraction:.4f}", {})[f"{seed}-{spin}"] = verify_row(
                    row, seed, spin, fraction)
    ranking = []
    for label, cases in table.items():
        if all(c["complete"] for c in cases.values()):
            ranking.append(dict(
                fraction=float(label),
                total=math.fsum(c["total"] for c in cases.values()),
                opening=math.fsum(c["opening"] for c in cases.values()),
                closing=math.fsum(c["closing"] for c in cases.values()),
                ratio=math.sqrt(math.fsum(c["total"] for c in cases.values())
                                / math.fsum(c["raw_total"] for c in cases.values())),
            ))
    ranking.sort(key=lambda row: (row["total"], row["fraction"]))
    ordered = len(ranking) == len(FRACTIONS) and ranking[0]["fraction"] == 0.4375
    return dict(complete=len(ranking) == len(table), fractions=table,
                ranking=ranking, ordering_preserved=ordered)


if __name__ == "__main__":
    print(json.dumps(review(), sort_keys=True, indent=2, allow_nan=False))
