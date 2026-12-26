#!/usr/bin/env python3
"""Replay the registered stratified disc measurements using only the standard library."""
import hashlib
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).parent / "rows"
HEADER = ("time steps rho_min p_min pressure height error vz ux uy bx by transverse centred "
          "face face_rms flux mass px py pz total gravity_balance wall heat seam orbit "
          "gravity shear background potential by_error")
LADDER = (24, 48, 96)
EQUILIBRIA = ("gaussian", "slab", "toroidal")
DYNAMIC = ("cooled", "adiabatic")
CONTROLS = ("centred", "displaced", "modulated", "sheared", "restart", "invalid")
CASES = [(mode, n) for mode in (*EQUILIBRIA, "channel") for n in LADDER]
CASES += [("half", 48)] + [(mode, n) for mode in DYNAMIC for n in LADDER[:2]]
BUDGET = ("mass", "px", "py", "pz", "total")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path, mode, n):
    lines = path.read_text().splitlines()
    end = 4 if mode.split("-")[0] in DYNAMIC else 8
    block = n * 5 // 2 * (2 if mode == "half" or mode.endswith("-half") else 1)
    require(lines[:2] == [f"RUN {mode} {n} 0 {end}", "COLUMNS " + HEADER], f"wrong case {path}")
    require(len(lines) == end + 5, f"wrong number of samples in {path}")
    require(re.fullmatch(fr"STATE {end} {end*block} [0-9a-f]{{64}}", lines[-2])
            and lines[-1] == f"COMPLETE {end} {end*block}", f"bad checkpoint or stop in {path}")
    rows = []
    for tick, line in enumerate(lines[2:-2]):
        words = line.split()
        require(len(words) == 1 + len(HEADER.split()) and words[0] == "ROW", "malformed sample")
        r = dict(zip(HEADER.split(), map(float, words[1:])))
        require(all(map(math.isfinite, r.values())), "nonfinite sample")
        require(r["time"] == tick/4 and int(words[2]) == block*tick, "inconsistent sample time")
        require(r["p_min"] <= r["pressure"] and 0 < r["height"] <= 3, "invalid pressure or height")
        require(all(r[k] >= 0 for k in ("error", "vz", "transverse", "centred", "face",
                                         "face_rms", "flux", "heat", "by_error")), "negative norm")
        require(r["heat"] >= (rows[-1]["heat"] if tick else 0), "negative heat increment")
        require((mode in ("cooled", "cooled-half") and tick > 0) or r["heat"] == 0, "unexpected cooling")
        rows.append(r)
    return rows


def bounds(rows):
    return all(r["rho_min"] > 0 and r["p_min"] > 0
               and max(abs(r[k]) for k in BUDGET) < 1e-9
               and r["flux"] < 1e-10 and r["centred"] < 1e-10 and r["face_rms"] < 0.1
               for r in rows)


def amplitude(rows):
    initial, final = rows[0], rows[-1]
    require(all(abs(initial[k] - 1e-5) < 1e-13 for k in ("ux", "uy")), "wrong MRI perturbation")
    lam = (math.pi/6)**2 * 3.7 / 1.3
    b = math.sqrt(15 / (16*lam)) / 0.75
    target = [x * 1e-5 * math.exp(1.5) for x in (1, 1, b, -b)]
    measured = [final[k] for k in ("ux", "uy", "bx", "by")]
    growth = math.log(math.hypot(*measured[:2]) / math.hypot(initial["ux"], initial["uy"])) / 2
    return growth, math.dist(target, measured) / math.hypot(*target)


def decreasing(values):
    return all(a > b for a, b in zip(values, values[1:]))


def verify_profiles(root):
    """Recompute the L1 errors from horizontal means of the plane-symmetric cases."""
    profiles = json.loads((root / "profiles.json").read_text())
    require(set(profiles) == {"slab", "toroidal"}, "incomplete vertical profiles")
    for mode, profile in profiles.items():
        path = root / "cases" / f"{mode}96.txt"
        row = read(path, mode, 96)[-1]
        require(profile["columns"] == ["z", "density", "pressure", "By"]
                and len(profile["planes"]) == 96
                and profile["state_sha256"] == path.read_text().splitlines()[-2].split()[-1],
                "mismatched profile source")
        expected, density, pressure, field_error = [], [], [], []
        for i, (z, rho, p, by) in enumerate(profile["planes"]):
            require(z == (i + 0.5)/16 - 3 and rho > 0 and p > 0 and math.isfinite(by),
                    "invalid vertical profile")
            expected.append(math.cosh(z)**-2 if mode == "slab" else math.exp(-0.5*z*z))
            density.append(rho)
            pressure.append(p)
            field_error.append(abs(by - 0.3*math.cos(math.pi*z/6)))
        error = sum(abs(a-b) for a, b in zip(density, expected))/sum(expected)
        require(abs(error - row["error"]) < 1e-10
                and abs(sum(pressure)/96 - row["pressure"]) < 1e-10
                and abs(sum(field_error)/96 - row["by_error"]) < 1e-10, "profile differs from rows")


def report(folder):
    data = {(m, n): read(folder / f"{m}{n}.txt", m, n) for m, n in CASES}
    checks = {f"{m}{n} source and field budgets": bounds(group) for (m, n), group in data.items()}
    print("| Equilibrium | Planes | Relative density error | Vertical RMS speed | Mean absolute By error |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for mode in EQUILIBRIA:
        last = [data[mode, n][-1] for n in LADDER]
        for n, row in zip(LADDER, last):
            magnetic = f"{row['by_error']:.5g}" if mode == "toroidal" else "—"
            print(f"| {mode} | {n} | {row['error']:.5g} | {row['vz']:.5g} | {magnetic} |")
        checks[f"{mode} density"] = decreasing([r["error"] for r in last]) and last[-1]["error"] < 0.01
        checks[f"{mode} speed"] = last[-1]["vz"] < 0.02
        if mode == "toroidal":
            checks["toroidal field"] = decreasing([r["by_error"] for r in last])
    print()
    print("| Channel | Planes | Growth / Ω | Relative mode error |")
    print("| --- | ---: | ---: | ---: |")
    values = {}
    for mode, n in [(m, n) for m, n in CASES if m in ("channel", "half")]:
        growth, error = amplitude(data[mode, n])
        values[mode, n] = growth, error
        print(f"| {mode} | {n} | {growth:.7f} | {error:.5g} |")
    checks["channel amplitude"] = decreasing([values["channel", n][1] for n in LADDER]) and values["channel", 96][1] < 0.05
    checks["channel growth"] = abs(values["channel", 96][0] / 0.75 - 1) < 0.02
    step = abs(values["channel", 48][0] - values["half", 48][0])
    checks["channel timestep"] = step < 0.002
    print()
    print(f"Absolute growth change with half steps {step:.4g}.")
    print()
    print("| Case | Grid | RMS height | Mean pressure | Transverse magnetic energy | Heat removed |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    for mode in DYNAMIC:
        for n in LADDER[:2]:
            group = data[mode, n]
            r = group[-1]
            print(f"| {mode} | {n//3}² × {n} | {r['height']:.6g} | {r['pressure']:.6g} | "
                  f"{r['transverse']:.5g} | {r['heat']:.5g} |")
            checks[f"{mode}{n} transverse"] = r["transverse"] > 1e-10
            checks[f"{mode}{n} gravity work"] = max(abs(x["gravity_balance"]) for x in group) < 1e-7
            if mode == "cooled":
                checks[f"{n} thermal response"] = (
                    r["heat"] > 0 and r["pressure"] < data["adiabatic", n][-1]["pressure"])
        for field in ("height", "pressure"):
            checks[f"{mode} {field}"] = abs(data[mode, 48][-1][field] / data[mode, 24][-1][field] - 1) < 0.05
    print()
    print("| Diagnostic | Peak over all samples |")
    print("| --- | ---: |")
    for title, keys in [("Conserved residual", BUDGET), ("Energy residual", ["total"]),
                        ("Vertical flux error", ["flux"]), ("Centred h div B", ["centred"]),
                        ("Local face h div B", ["face"]), ("Relative RMS face error", ["face_rms"]),
                        ("Gravity work identity", ["gravity_balance"])]:
        peak = max(abs(r[k]) for rows in data.values() for r in rows for k in keys)
        print(f"| {title} | {peak:.4g} |")
    print()
    failed = [k for k, ok in checks.items() if not ok]
    print("Failed " + ", ".join(failed) if failed else "All stratified evolution checks pass.")
    return not failed


def verify(root, *, first=False, source="506fa3d7", cases=CASES):
    metadata = json.loads((root / "manifest.json").read_text())
    if first:
        source = "dbea480a"
    require(metadata["gate_revision"] == metadata["driver_revision"]
            and metadata["driver_revision"].startswith(source), "incorrect build")
    records = metadata["records"]
    expected = {"controls/" + key + ".txt" for key in CONTROLS}
    expected.update(f"cases/{case}{n}.txt" for case, n in cases)
    if first:
        expected.add("cases/half24.txt")
    require(set(records) == expected, "missing or extra executions")
    binaries = {}
    for key, record in records.items():
        raw = (root / key).read_bytes()
        stopped = first and key == "cases/channel24.txt"
        require(record["status"] == int(stopped) and hashlib.sha256(raw).hexdigest() == record["rows_sha256"],
                "unexpected status or damaged run " + key)
        binary = record["solver_sha256"]
        control = key.startswith("controls/")
        require(re.fullmatch("[a-f0-9]{64}", binary) and
                binaries.setdefault(control, binary) == binary, "changed solver")
        if control:
            require(b"test result: ok. 1 passed; 0 failed" in raw, "control failed " + key)
        elif stopped:
            require(raw.startswith(b"RUN channel 24 0 8\n") and b"\nCOMPLETE" not in raw
                    and raw.endswith(b'Error: "tick 2 step 48: step exceeds shearing face CFL bound"\n')
                    and "checkpoint_sha256" not in record, "missing original CFL rejection")
        else:
            require(re.fullmatch("[a-f0-9]{64}", record["checkpoint_sha256"]), "missing checkpoint")
    if first:
        for mode, n in CASES + [("half", 24)]:
            if (mode, n) != ("channel", 24):
                read(root / "cases" / f"{mode}{n}.txt", mode, n)
    mpi = (root / "mpi.txt").read_bytes()
    require(hashlib.sha256(mpi).hexdigest() == metadata["mpi_sha256"], "MPI log changed")
    lines = mpi.decode().splitlines()
    require(len(lines) == 13 and lines[-1] == "COMPLETE"
            and re.fullmatch("[0-9a-f]{64}  disc-mpi", lines[0]), "missing MPI records")
    for start, tick in [(1, 2), (3, 2), (5, 1), (7, 2)]:
        require(re.fullmatch(fr"STATE {tick} {60*tick} [a-f0-9]{{64}}", lines[start])
                and lines[start+1] == f"COMPLETE {tick} {60*tick}", "invalid MPI result")
    digest = lines[9].split()[0]
    require(lines[1] == lines[3] == lines[7] and re.fullmatch("[a-f0-9]{64}", digest)
            and lines[9:12] == [digest+"  "+f+".bin" for f in ("single", "double", "resumed")],
            "different MPI states")


if __name__ == "__main__":
    try:
        folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
        verify(folder / "first", first=True)
        verify(folder)
        verify_profiles(folder)
        sys.exit(0 if report(folder / "cases") else 1)
    except (ValueError, KeyError, OSError, IndexError, OverflowError, ZeroDivisionError) as err:
        print(f"Invalid evidence: {err}", file=sys.stderr)
        sys.exit(2)
