#!/usr/bin/env python3
"""Replay the three-grid projected histories, including the failed first release at 32³."""
from hashlib import sha256
import json

import capacity
from report import HERE, histories, pairs, reader_inputs, require, review, verify

FINE_BUILD = "5dd47c48b07a3bb88378f0b10382baf1bb49b7dc"
SOLVER = "fbd0418fadd6938e7e48d22201fa9c75b25afe877d074d56013bd74bcd0373dd"
CONTROLS = "0e866eed88bf51d4f463adf761d48c07bdbed50b4ef13b8dbc1954f0779dd321"
COMPARISON = "b90bba67c6bc473375368a850dc0797358765fed749e5181a445120efd00b5b4"
REJECTED = "f01ab69f14d061a94d61b59f2bbb19a2ea32f44906503e48be1a36a4bfce03b0"
ACCEPTED = "981d447428b1d350f09c6cc31c5800db76ae17e96c5c02f5a2c7b0411fda947d"
CASES = {f"{seed}-{spin}-32": (seed, spin, 32) for seed in pairs.SEEDS for spin in pairs.SIGNS}


def command(seed, spin, n, steps):
    return ["bash", "-ec",
            f"timeout 3600 ./solver --projected {seed} {spin} {n} {steps} --surface record.faces "
            f"--work work.txt > solver.txt && timeout 3600 python3 -B fine.py {seed} {spin} "
            "solver.txt record.faces work.txt"]


def rejected():
    raw = (HERE/"fine-cfl.json").read_bytes()
    rows = json.loads(raw)
    require(sha256(raw).hexdigest() == REJECTED and rows.keys() == CASES.keys(), "rejected inventory")
    for key, args in CASES.items():
        row = rows[key]
        job = row["metadata"]
        receipt = row["receipt"]
        error = row["error"]
        require(row["workflow"] == f"om26-cp28d-{key}.1" and row["return_code"] == 1
                and job["args"] == command(*args, 32) and job["inputs"]["solver"] == SOLVER
                and all(h+"  "+k in receipt for k, h in job["inputs"].items())
                and "status 1" in receipt and sha256(error.encode()).hexdigest()+"  progress" in receipt
                and error == 'Error: "isolated step 1: old-stage CFL exceeded"\n', "CFL receipt "+key)
    return len(rows)


def ladder():
    previous = review(64)
    require(previous == json.loads((HERE/"results.json").read_bytes()), "first two clocks")
    base = HERE.parent.parent
    torque = HERE.parent/"torque"
    files = [HERE/"report.py", HERE/"test_report.py", HERE/"steps-64/guide-plus-8.txt",
             base/"specific.py", base/"field/contrast.py", HERE.parent/"pairs.py",
             torque/"compare.py", torque/"torque.py", torque/"verify.py", torque/"through-64.json"]
    inputs = reader_inputs()
    inputs.update({p.name: sha256(p.read_bytes()).hexdigest() for p in files})
    verify.control_packet(HERE/"comparison-controls", COMPARISON, {"cp28w": 6}, inputs)
    failed = rejected()
    controls = verify.control_packet(HERE/"fine-controls", CONTROLS, {"cp28f": 25})
    require(controls["revision"] == FINE_BUILD, "fine build")
    scripts = dict(reader_inputs(), solver=SOLVER)
    scripts["fine.py"] = sha256((HERE/"fine.py").read_bytes()).hexdigest()
    fine = histories(HERE/"fine", 64, None, scripts, controls, group="cp28g", digest=ACCEPTED,
                     cases_to_run=CASES, command_line=command, cpu=8, memory=16)
    cases = dict(previous["clocks"]["64"]["cases"], **fine["cases"])
    # Quantify both refinement differences at fixed dt. No fitted convergence order.
    grid = {}
    for seed in pairs.SEEDS:
        for spin in pairs.SIGNS:
            for n in pairs.GRIDS:
                coarse, refined = [cases[f"{seed}-{spin}-{side}"] for side in (n, 2*n)]
                changes = {k: refined[k]-coarse[k] for k in ("peak_contrast", "impulse_distortion")}
                for k, v in refined["metrics"].items():
                    if v is not None:
                        changes[k] = v-coarse["metrics"][k]
                grid[f"{seed}-{spin}-{2*n}-minus-{n}"] = changes
    return dict(source=FINE_BUILD, binary=SOLVER, rust=CONTROLS, comparison=COMPARISON,
                rejected=failed, cfl=REJECTED,
                coarse_manifest=previous["clocks"]["64"]["manifest"], fine=fine,
                fine_minus_coarse=grid, passed=True)


if __name__ == "__main__":
    try:
        capacity.review()
        print(json.dumps(ladder(), indent=2, sort_keys=True, allow_nan=False))
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as error:
        raise SystemExit(f"invalid ladder: {error}")
