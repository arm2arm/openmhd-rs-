#!/usr/bin/env python3
"""Replay the two closed-form vertical support ladders from Rust stdout."""

import argparse
import hashlib
import json
import math
from pathlib import Path


def measurements(directory, manifest, profile, stage, errors):
    case = f"{profile.lower()}_{stage}"
    data = (directory / f"{case}.txt").read_bytes()
    if manifest is not None:
        run = manifest["runs"][case]
        if run["archived_sha256"] != hashlib.sha256(data).hexdigest():
            raise ValueError(f"{case}: archived stdout digest mismatch")
        if run["args"][1:] != [case, "--exact", "--nocapture"]:
            raise ValueError(f"{case}: unexpected test invocation")
        if run["return_code"] != 0:
            errors.append(f"{case}: workflow exit {run['return_code']}")

    lines = data.decode().splitlines()
    runs = [i for i, line in enumerate(lines) if line.startswith("running ")]
    ends = [i for i, line in enumerate(lines) if line.startswith("test result:")]
    if (len(runs) != 1 or len(ends) != 1 or runs[0] >= ends[0]
            or lines[runs[0]] != "running 1 test"):
        raise ValueError(f"{case}: expected a single Rust test")
    # Rust may put the test name before the first measurement or just before 'ok'.
    prefix = f"test {case} ... "
    body = lines[runs[0] + 1:ends[0]]
    if sum(line.startswith(prefix) for line in body) != 1:
        raise ValueError(f"{case}: wrong or repeated test name")
    body = [line.removeprefix(prefix) for line in body]
    if (body.count("ok") != 1 or not lines[ends[0]].startswith(
            "test result: ok. 1 passed; 0 failed; 0 ignored;")):
        errors.append(f"{case}: test did not pass")

    rows = [line.split() for line in body if line.startswith(("STATIC ", "HOLD "))]
    expected = [(str(n),) for n in (24, 48)] if stage == "static" else [
        (str(n), flag) for n in (24, 48) for flag in ("true", "false")]
    if len(rows) != len(expected):
        errors.append(f"{case}: expected {len(expected)} measurements, found {len(rows)}")
    for row, key in zip(rows, expected):
        head = [stage.upper(), profile, *key]
        if row[:len(head)] != head:
            raise ValueError(f"{case}: unexpected profile, grid, or gravity ordering")
        # Preserve the gravity flag for the hold comparison.
        yield int(key[0]), row[3:]


def numbers(fields, count, label):
    values = list(map(float, fields))
    if len(values) != count or not all(math.isfinite(x) for x in values):
        raise ValueError(f"{label}: missing or nonfinite measurements")
    return values


def show(label, values):
    print(f"| {label} | " + " | ".join(f"{x:.6g}" for x in values) + " |")


def static(rows, profile, errors):
    previous = [math.inf] * 5
    for n, fields in rows:
        label = f"{profile} | {n}"
        values = numbers(fields, 7, label)
        show(label, values)
        if min(values) < 0:
            errors.append(f"{label}: negative error")
        limits = ([0.015, 0.015, 0.04, 0.04, 0.08] if n == 24
                  else [0.005, 0.005, 0.012, 0.012, 0.03])
        for j, channel in enumerate(("force", "potential", "gas", "dust", "balance")):
            if values[j] >= min(limits[j], previous[j]):
                errors.append(f"{label}: {channel} limit or refinement")
        if values[5] >= 2e-12 or values[6] >= 1e-10:
            errors.append(f"{label}: horizontal acceleration or net force")
        previous = values[:5]


def hold(rows, profile, errors):
    previous = [math.inf, math.inf]
    for n, fields in rows:
        active = fields[0] == "true"
        steps = int(fields[1])
        label = f"{profile} | {n} | {fields[0]} | {steps}"
        values = numbers(fields[2:], 10, label)
        show(label, values)
        gas, dust, hg, hd, rms, drift, outward, mg, md, net = values
        if steps < 1 or min(hg, hd) <= 0 or min(gas, dust, rms, drift, mg, md, net) < 0:
            errors.append(f"{label}: invalid steps, heights or norms")
        if max(mg, md, net) >= 1e-10:
            errors.append(f"{label}: mass or net force")
        if active:
            shape, velocity, slip = (0.02, 0.03, 0.15) if n == 24 else (0.01, 0.015, 0.08)
            if max(gas, dust, abs(hg - 1), abs(hd - 1)) >= shape:
                errors.append(f"{label}: profile or height")
            if rms >= velocity or drift >= slip:
                errors.append(f"{label}: gas speed or drift")
            if gas >= previous[0] or dust >= previous[1]:
                errors.append(f"{label}: profile refinement")
            previous = [gas, dust]
        elif outward <= 0 or rms <= 0.05 or hg <= 1 or net != 0:
            errors.append(f"{label}: gravity-off control")


def report(directory, static_only):
    provenance = directory / "provenance.json"
    manifest = json.loads(provenance.read_text()) if provenance.exists() else None
    errors = []
    print("| Case | N | Force | Potential | Gas | Dust | Support | Horizontal | Net |")
    print("| --- |" + " ---: |" * 8)
    for profile in ("Mixture", "Trace"):
        static(measurements(directory, manifest, profile, "static", errors), profile, errors)
    if not static_only and not errors:
        print("\n| Case | N | Gravity | Steps | Gas | Dust | Hg/Hg0 | Hd/Hd0 | "
              "Gas RMS | Drift RMS | Expansion | Gas mass | Dust mass | Net |")
        print("| --- |" + " ---: |" * 13)
        for profile in ("Mixture", "Trace"):
            hold(measurements(directory, manifest, profile, "hold", errors), profile, errors)
    if errors:
        raise SystemExit("\n".join(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory with <test_name>.txt logs")
    parser.add_argument("--static", action="store_true", help="only check the two static cases")
    args = parser.parse_args()
    report(args.directory, args.static)
