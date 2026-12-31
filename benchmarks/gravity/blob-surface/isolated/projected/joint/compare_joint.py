#!/usr/bin/env python3
"""Verify the joint opening-fraction runs and summarize their mismatch totals."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import shlex
import sys

HERE = Path(__file__).resolve().parent
STENCIL = HERE.parent / "stencil"
PROJECTED = HERE.parent
if (STENCIL / "measure.py").is_file():
    sys.path.insert(0, str(STENCIL))
import measure
from measure import LIMIT, audit, check, iso, require, specific, surface

FRACTIONS = [0.25, 0.3125, 0.375, 0.4375, 0.5, 0.5625, 0.625, 0.6875, 0.75]
SEEDS = ("guide", "zero")
SPINS = ("plus", "minus")
RUST_TESTS = [
    "tests::spin_grid_preserves_legacy_and_fixed_endpoint",
    "tests::spin_grid_rejects_invalid_requests",
    "tests::spin_zero_restricts_grid_and_clock",
    "tests::spin_zero_matches_rotating_material",
    "tests::spin_pair_preserves_blob_density_pressure_and_guide",
    "tests::spin_pair_reverses_angular_momentum_without_bulk_motion",
    "tests::initial_frame_records_every_cell_and_its_density",
    "tests::gas_kick_is_atomic_and_preserves_thermal_state",
    "tests::fixed_mhd_impulse_preserves_field_pressure_and_restart",
    "isolated::joint::tests::joint_fraction_is_bounded",
    "isolated::joint::tests::joint_step_balances_work_and_entropy",
    "isolated::live::tests::exact_saving",
    "isolated::live::tests::rejects_missing_margin",
    "isolated::live::tests::guard_rejects_bad_energy_and_entropy",
    "isolated::opening::tests::reciprocal_opening",
    "isolated::opening::tests::signed_transport",
    "isolated::projected::tests::projected_root_keeps_small_work_and_identity",
    "isolated::projected::tests::projected_root_rejects_unsupported_work",
    "isolated::projected::tests::projected_options_keep_legacy_work_separate",
    "isolated::projected::tests::projected_fine_lanes_preserve_direct_pairs",
    "isolated::projected::tests::projected_impulse_keeps_the_raw_field_and_matches_pair_energy",
    "isolated::stencil::tests::closest_admissible_pair",
    "isolated::stencil::tests::reject_reversed_or_missing_saving",
    "isolated::stencil::tests::periodic_stencil_keeps_pair_force",
    "isolated::torque::tests::torque_options_are_closed",
    "isolated::torque::tests::torque_files_are_exclusive",
    "isolated::torque::tests::torque_ledger_preserves_kinetic_step",
    "isolated::tests::isolated_options_are_closed",
    "isolated::tests::finite_cube_has_no_periodic_images_or_self_force",
    "isolated::tests::heun_work_closes_the_pair_energy",
    "isolated::tests::magnetic_step_exchanges_gas_and_potential_energy",
    "surface::tests::spin_headers_keep_legacy_baseline",
    "surface::tests::spin_grid_headers_follow_resolution_and_clock",
    "surface::tests::spin_zero_headers_are_distinct",
    "surface::tests::ledger_preserves_the_kicked_magnetic_step",
]
READER_TESTS = ["faces", "unequal", "clipped", "unsupported", "no_saving", "joint_fraction"]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def key(seed, spin, fraction):
    k = round(fraction * 16)
    require(k in range(4, 13) and k / 16 == fraction, "fraction grid")
    return f"joint-{seed}-{spin}-t{k}"


def inputs():
    files = {
        "measure.py": STENCIL / "measure.py",
        "check.py": PROJECTED / "opening/live/check.py",
        "audit.py": PROJECTED / "audit.py",
        "seam.py": PROJECTED / "seam.py",
        "transport.py": PROJECTED / "transport.py",
        "isolated.py": PROJECTED.parent / "isolated.py",
        "check_surface.py": PROJECTED.parent.parent / "check_surface.py",
        "field.py": PROJECTED.parent.parent / "field/field.py",
        "specific.py": PROJECTED.parent.parent / "specific.py",
        "spin.py": PROJECTED.parent.parent / "spin.py",
        "spin_grid.py": PROJECTED.parent.parent / "spin_grid.py",
    }
    return {name: digest(path) for name, path in files.items()}


def command_hash(args):
    quoted = " ".join(shlex.quote(str(a)) for a in args)
    return digest_bytes(quoted.encode())


def packet(meta, body, memory):
    require(meta["cpu"] == meta["threads"] == 1 and meta["memory"] == memory, "REANA request")
    lines = meta["receipt"].splitlines()
    require(len(lines) >= 9 and lines[0] == meta["start"] and lines[-3] == meta["end"],
            "receipt times")
    require(lines[-2] == "status 0" and lines[-1] == meta["output_sha256"] + "  progress",
            "receipt exit or output")
    require(digest_bytes(body) == meta["output_sha256"], "output digest")
    for name, value in meta["inputs"].items():
        require(value + "  " + name in lines[5:-3], "input digest " + name)
    require(meta["resources"][0] == "x86_64"
            and meta["resources"][1].isdigit() and int(meta["resources"][1]) > 0,
            "worker resources")
    require(meta["image_sha256"] == "aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7",
            "runtime image")


def controls():
    rust = read(HERE / "rust.json")
    reader = read(HERE / "reader.json")
    require(rust["controls"] and reader["controls"], "control inventory")
    require(len(rust["controls"]) == len(RUST_TESTS)
            and len({c["args"][2] for c in rust["controls"]}) == len(RUST_TESTS),
            "Rust method count")
    for control, method in zip(rust["controls"], RUST_TESTS):
        packet(control, control["progress"].encode(), "2Gi")
        require(control["args"] == ["./solver", "--exact", method, "--include-ignored"],
                "Rust method arguments")
        require(control["command_sha256"] == command_hash(control["args"]), "Rust command hash")
        require(f"test {method} ... ok" in control["progress"]
                and "1 passed; 0 failed" in control["progress"]
                and "34 filtered out" in control["progress"], "Rust method result")
    require(len(reader["controls"]) == len(READER_TESTS), "reader method count")
    expected = dict(inputs(), **{"test_measure.py": digest(STENCIL / "test_measure.py")})
    for control, name in zip(reader["controls"], READER_TESTS):
        packet(control, control["progress"].encode(), "1Gi")
        require(control["args"] == ["python3", "-B", "-m", "unittest", "-v",
                                    "test_measure.Reader.test_" + name], "reader arguments")
        require(control["inputs"] == expected, "reader inputs")
        require(control["command_sha256"] == command_hash(control["args"]), "reader command hash")
        require("Ran 1 test" in control["progress"]
                and control["progress"].strip().endswith("OK"), "reader result")
    return rust["controls"] + reader["controls"]


def verify_row(row, seed, spin, fraction, n=8):
    require(row["name"] == f"joint-{seed}-{spin}", "row identity")
    if row["accepted"] == 0:
        require(row.get("failed") and "steps" not in row, "empty failure record")
        return dict(complete=False, accepted=0, failed=row["failed"], fraction=fraction)
    require(row["fraction"] == fraction and row["accepted"] == len(row["steps"])
            and 0 < row["accepted"] <= 32, "accepted inventory")
    complete = row["accepted"] == 32 and row["code"] == 0 and not row["failed"] and row["passed"]
    require(complete or row["accepted"] < 32, "unexpected complete failure")
    prior = json.loads(gzip.decompress(
        (PROJECTED / "opening/live/rows" / f"{seed}-{spin}-8.json.gz").read_bytes()))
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
    manifest = read(HERE / "runs.json")
    protocol_sha = digest(HERE / "PROTOCOL.md")
    require(manifest["protocol_sha256"] == protocol_sha, "protocol digest")
    require(digest(HERE / "rust.json") == manifest["preflight"]["rust.json"]
            and digest(HERE / "reader.json") == manifest["preflight"]["reader.json"],
            "control manifest digest")
    controls()
    expected_inputs = inputs()
    jobs = manifest["runs"]
    keys = [key(seed, spin, fraction) for fraction in FRACTIONS
            for seed in SEEDS for spin in SPINS]
    require(set(jobs) == set(keys), "history inventory")
    solver = jobs[keys[0]]["inputs"]["solver"]
    table = {}
    for fraction in FRACTIONS:
        for seed in SEEDS:
            for spin in SPINS:
                k = key(seed, spin, fraction)
                job = jobs[k]
                raw = gzip.decompress((HERE / "rows" / (k + ".json.gz")).read_bytes())
                packet(job, raw, "6Gi")
                args = ["python3", "-B", "measure.py", "joint", seed, spin, "8", repr(fraction)]
                require(job["args"] == args and job["command_sha256"] == command_hash(args),
                        "history command")
                require(job["inputs"] == dict(expected_inputs, solver=solver), "history inputs")
                row = json.loads(raw)
                table.setdefault(f"{fraction:.4f}", {})[f"{seed}-{spin}"] = verify_row(
                    row, seed, spin, fraction)
    complete_ranking = []
    for label, cases in table.items():
        if all(c["complete"] for c in cases.values()):
            complete_ranking.append(dict(
                fraction=float(label),
                total=math.fsum(c["total"] for c in cases.values()),
                opening=math.fsum(c["opening"] for c in cases.values()),
                closing=math.fsum(c["closing"] for c in cases.values()),
                ratio=math.sqrt(math.fsum(c["total"] for c in cases.values())
                                / math.fsum(c["raw_total"] for c in cases.values())),
            ))
    complete_ranking.sort(key=lambda row: (row["total"], row["fraction"]))
    return dict(complete=len(complete_ranking) == len(table), fractions=table,
                complete_ranking=complete_ranking)


if __name__ == "__main__":
    print(json.dumps(review(), sort_keys=True, indent=2, allow_nan=False))
