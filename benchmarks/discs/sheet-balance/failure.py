#!/usr/bin/env python3
"""Replay the archived stage-5 stop. This post-hoc report cannot release a run."""

from hashlib import sha256
import json
import math
import re

import check as ladder
from check import HERE, S, close, pilot, require


ROWS = HERE / "rows"


def receipts():
    meta = json.loads((ROWS / "provenance.json").read_text())
    executable = meta["binaries"]["sheet-stress"]
    for name, status in (("g53", 0), ("g2", 1)):
        case = f"{name}-5"
        job = meta["runs"][case]
        raw = (ROWS / f"{case}.txt").read_bytes()
        require(job["return_code"] == status
                and job["args"] == ["timeout", "900", "./solver", "--balance", name, "5"]
                and job["inputs"]["solver"] == executable
                and job["output_sha256"] == job["archived_sha256"] == sha256(raw).hexdigest(),
                f"receipt mismatch for {case}")
    return executable


def power(rows):
    return [S * math.fsum(r[k] for k in pilot.STRESSES) for r in rows]


def trapezoid(values):
    return math.fsum((a + b) / 2 for a, b in zip(values, values[1:])) / (len(values) - 1)


def ledger(rows, gamma):
    """Signed area rates on equally spaced, verified epochs."""
    duration = rows[-1]["t"] - rows[0]["t"]

    def rate(key):
        return (rows[-1][key] - rows[0][key]) / duration

    rates = {k: rate(k) for k in ("kinetic", "magnetic", "potential")}
    rates["thermal"] = rate("pressure") / (gamma - 1)
    return {"energy_rate": rates, "storage": math.fsum(rates.values()),
            "cooling": rate("cooled"), "shear_power": trapezoid(power(rows)),
            "gravity_balance_rate": rate("gravity_balance")}


def diagnose(rows, gamma):
    """Compare the same unit interval in both histories using already saved samples."""
    block = rows[48:65]
    require(len(block) == 17 and block[0]["t"] == 3 and block[-1]["t"] == 4, "wrong interval")
    result = ledger(block, gamma)
    cooling = result["cooling"]
    required = result["storage"] + cooling
    residual = required - result["shear_power"]
    samples = power(block)
    coarse = trapezoid(samples[::2])
    simpson = (samples[0] + samples[-1] + 4 * math.fsum(samples[1:-1:2])
               + 2 * math.fsum(samples[2:-1:2])) / 48
    # Compare sampled quadratures only. The registered rule always uses
    # every saved sample and the trapezoid, including for the failed case.
    quarters = []
    for i in range(0, 16, 4):
        part = ledger(block[i:i + 5], gamma)
        quarters.append(0.25 * (part["storage"] + part["cooling"] - part["shear_power"]))
    close(math.fsum(quarters), residual, "sum of quarter contributions")
    result.update(residual=residual, residual_over_cooling=residual / cooling,
                  margin_above_limit=abs(residual) - 0.1 * cooling,
                  half_cadence_ratio=(required - coarse) / cooling,
                  simpson_ratio=(required - simpson) / cooling,
                  quarter_integrals=quarters,
                  max_budget=max(r["budget"] for r in block))
    return result


def stopped(reference, executable):
    path = ROWS / "g2-5.txt"
    # Confirm that the unchanged release reader rejects exactly this history.
    try:
        ladder.replay(path, "g2", 2, 5, reference, None)
    except ValueError as exc:
        require(str(exc) == "failed window energy check", f"unexpected failure: {exc}")
    else:
        raise ValueError("the archived failure was accepted")

    lines = iter(path.read_text().splitlines())
    require(next(lines) == f"BALANCE_V1 g2 32 5 {executable}"
            and next(lines).split() == ["COLUMNS", *pilot.COLUMNS]
            and next(lines).split() == ["MEANS", *pilot.MEANS], "wrong g2 header")
    rows, earlier = [], []
    for index in range(65):
        row = pilot.parse(next(lines), "ROW", pilot.COLUMNS)
        pilot.check_row(row, index, 2)
        if index < len(reference):
            for key, target in reference[index].items():
                close(row[key], target, f"g2 pilot row {index} {key}")
        if index:
            require(row["cooled"] > rows[-1]["cooled"], "non-increasing cooling")
        else:
            pilot.initial(row, 2)
        rows.append(row)
        for start in {16: [0], 32: [16, 0], 40: [0], 48: [32]}.get(index, []):
            earlier.append(ladder.measure(rows[start:], 2, next(lines)))
        if index == 32:
            require(re.fullmatch(r"STATE 2 [0-9a-f]{64}", next(lines)), "missing g2 state at 2")

    printed = pilot.parse(next(lines), "WINDOW", pilot.MEANS)
    require(list(lines) == ['Error: "failed finite-window energy account"'], "wrong g2 stop")
    block = rows[48:65]
    info = diagnose(rows, 2)
    # Rebuild every failed WINDOW field without relaxing pilot.window.
    mean = {k: trapezoid([r[k] for r in block]) for k in (*pilot.STRESSES, "alpha", "pressure", "q")}
    stress = math.fsum(mean[k] for k in pilot.STRESSES)
    mean.update(start=3, end=4, weighted=stress / (3 * mean["pressure"]),
                prediction=1 / 90, cooling_law=mean["pressure"] / 20)
    for key in ("shear_power", "cooling", "storage", "residual"):
        mean[key] = info[key]
    for key in pilot.MEANS:
        close(mean[key], printed[key], f"g2 final window {key}")
    require(mean["cooling"] > 0 and abs(mean["cooling_law"] / mean["cooling"] - 1) < 0.001
            and abs(mean["residual"]) >= 0.1 * mean["cooling"], "wrong cause of stop")
    return {"samples": len(rows), "earlier_windows": earlier, "failed_window": mean,
            "interval_3_to_4": info}


def main():
    executable = receipts()
    reference = ladder.prerequisites()
    path = ROWS / "g53-5.txt"
    digest, _, complete = ladder.replay(path, "g53", 5 / 3, 5, reference["g53"], None)
    require(executable == digest, "wrong g53 executable")
    rows = [pilot.parse(s, "ROW", pilot.COLUMNS) for s in path.read_text().splitlines()
            if s.startswith("ROW ")]
    complete.update(samples=len(rows), interval_3_to_4=diagnose(rows, 5 / 3))
    result = {"stage_5": "failed", "later_stages_released": False, "executable_sha256": digest,
              "g53": complete, "g2": stopped(reference["g2"], digest)}
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
