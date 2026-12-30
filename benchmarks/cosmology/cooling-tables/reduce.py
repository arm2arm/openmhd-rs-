"""REANA reduction of all #547 command receipts and emitted measurements."""

from hashlib import sha256
import json
from math import exp, isclose, log2
from pathlib import Path
import re
import sys


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(data):
    return sha256(data).hexdigest()


def records(path, *, controls=14, paths=8):
    raw = Path(path).read_bytes()
    runs = json.loads(raw)
    build = runs["build"]
    require(build["status"] == "finished" and build["threads"] <= 4, "build")
    require(build["memory.max"] == str(16 << 30), "build memory")
    prefix = "om26-ct547-" + build["plan"][:10] + "-"
    require(runs["workflow"] == prefix + "build.1", "build workflow")
    fmt, lint, compile_only, listing = build["commands"]
    require(all(row["status"] == 0 for row in build["commands"]), "preflight")
    require(fmt["argv"] == ["cargo", "fmt", "--all", "--", "--check"], "format")
    require(lint["argv"][1] == "clippy" and lint["argv"][-2:] == ["-D", "warnings"], "lint")
    require(compile_only["argv"][1] == "test" and "--no-run" in compile_only["argv"], "compile")
    require(listing["argv"][1:] == ["cooling_table::", "--list", "--format", "terse"], "list")
    require(sorted(job["test"] for job in runs["tests"]) == build["tests"], "test list")
    require(len(set(build["tests"])) == controls + paths, "coverage")
    controls_end, paths_start = [], []
    data = {}
    for job in runs["tests"]:
        name = job["test"]
        leaf = name.split("::")[-1]
        require(job["workflow"] == prefix + leaf.replace("_", "-") + ".1", "workflow")
        require(job["status"] == "finished" and job["start"] >= runs["end"], "ordering")
        if leaf.startswith("zone_"):
            paths_start.append(job["start"])
        else:
            controls_end.append(job["end"])
        text = job["progress"]
        lines = job["receipt"].splitlines()
        require(lines[0] == build["executable"] + "  unit", "program")
        require(lines[1] == digest(job["command"].encode()) + "  execute.sh", "script")
        require(f"timeout 200 ./unit --exact {name} --nocapture >" in job["command"], "command")
        require(lines[4] == str(2 << 30), "memory")
        require(lines[-2:] == ["status 0", digest(text.encode()) + "  progress"], "receipt")
        require("test " + name + " ... " in text and "1 passed; 0 failed" in text, "test result")
        data[leaf] = [line.split(" ... ")[-1].split() for line in text.splitlines()]
    require(len(controls_end) == controls and len(paths_start) == paths and
            max(controls_end) <= min(paths_start), "release order")
    return data, dict(revision=build["revision"], receipts=digest(raw),
                      tests=len(data), executable=build["executable"])


def measure(path, *, controls=14, paths=8):
    data, result = records(path, controls=controls, paths=paths)

    def values(label, key):
        return [r[1:] for r in data[label] if r and r[0] == key]

    def unique(label, key):
        row, = values(label, key)
        return row

    def identity(labels):
        key, = {unique(label, "TABLE")[0] for label in labels}
        require(re.fullmatch("[0-9a-f]{64}", key), "model identity")
        return key

    hot = ["hot_zero_metal", "hot_enriched", "hot_knots_and_feedback_bounds",
           "zone_hot_zero", "zone_hot_enriched"]
    synthetic = ["exact_knots"] + [k for k in data if k.startswith(("zone_enriched_", "zone_zero_"))]
    uv = "direct_primordial_with_synthetic_uv"
    result["identities"] = dict(analytic=identity(synthetic), hot=identity(hot),
                                synthetic_uv=identity([uv]))
    require(len(set(result["identities"].values())) == 3, "different models")
    result["interpolation"] = float(unique("independent_interior_and_face_values", "OFF_GRID")[0])
    require(result["interpolation"] <= 1e-12, "interpolation")
    roots = [list(map(float, r)) for r in values("sign_and_stable_root", "ROOT")]
    require(len(roots) == 4, "equilibrium inventory")
    for m, temperature, relative, residual in roots:
        require(abs(temperature / 1e4 * (1 + m) / (2 + m / 4) - 1) <= 1e-12 and
                max(relative, residual) <= 1e-12, "equilibrium")
    result["roots_m_kelvin_relative_residual"] = roots
    cmb = [list(map(float, r)) for r in values("microwave_changes_sign_once", "CMB")]
    require(len(cmb) == 3 and cmb[0][1] < cmb[1][1] == 0. < cmb[2][1], "CMB signs")
    result["cmb_kelvin_loss"] = cmb
    errors = {field: float(e) for field, e in values(uv, "SYNTHETIC_UV")}
    require(set(errors) == {"cooling", "heating", "electrons", "energy"}
            and max(errors.values()) <= 0.01, "matched primordial")
    result["synthetic_uv_relative"] = errors
    result["hot"] = {}
    for tag, source, metal in [("zero", hot[0], 0.), ("enriched", hot[1], 0.015)]:
        table = {}
        for m, field, value, reference, relative in values(source, "HOT"):
            require(float(m) == metal and float(relative) <= 0.002, "hot rate")
            table[field] = dict(sample=float(value), reference=float(reference), error=float(relative))
        require(set(table) == {"energy", "cooling", "electrons", "seconds"}, "hot inventory")
        test = "zone_hot_" + tag
        m, seconds, u0, u1, residual = map(float, unique(test, "HOT_PATH"))
        require(m == metal and 0. < u1 < u0 and residual <= 1e-10, "hot trajectory")
        require(isclose(seconds, 0.02 * table["seconds"]["reference"], rel_tol=1e-12), "duration")
        if metal == 0.:
            error, balance = map(float, unique(test, "DIRECT"))
            require(error <= 0.002 and balance <= 1e-10, "direct trajectory")
            table.update(relative_direct=error, direct_balance=balance)
        table.update(duration=seconds, energy0=u0, energy1=u1, balance=residual)
        result["hot"][tag] = table
    result["zones"] = {}
    for case, m in [("zero", 0.), ("enriched", 0.5)]:
        seq = []
        for n in (8, 16, 32):
            label = f"zone_{case}_{n}"
            abundance, steps, energy, exact, error, residual = map(float, unique(label, "PATH"))
            require(abundance == m and steps == n and residual <= 1e-10, "one-zone inputs")
            equilibrium = (2 + m / 4) / (1 + m)
            expected = 1e8 * (equilibrium + (4 - equilibrium) * exp(-0.25))
            require(isclose(exact, expected, rel_tol=1e-12), "exact history")
            require(abs(abs(energy / expected - 1.) - error) <= 1e-12, "normalized error")
            row = dict(n=n, energy=energy, exact=exact, error=error, balance=residual)
            if seq:
                row["order"] = log2(seq[-1]["error"] / error)
                require(row["order"] >= 0.9, "time refinement")
            seq.append(row)
        require(seq[-1]["error"] <= 1e-3, "finest error")
        result["zones"][case] = seq
    return result


if __name__ == "__main__":
    print(json.dumps(measure(sys.argv[1]), indent=2, sort_keys=True, allow_nan=False))
