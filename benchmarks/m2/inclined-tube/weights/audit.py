"""Verify the frozen tube screen sweep and score each registered weight."""
import argparse
import hashlib
import io
import json
import lzma
import math
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"frozen"))
import reduce as frozen

require, sha = frozen.require, frozen.sha
WEIGHTS = ("quarter", "mesh", "d64", "d8", "one", "eight")
FILES = (*frozen.FILES, "weights.txt.xz")
CONTROLS = ("identity", "no_increment", "reject_face_change",
            "mesh_identity", "invalid_weight", "squared_remainder")
READERS = ("solves", "history", "scoring")


def names(case):
    return [w for w in WEIGHTS if w != "mesh" or case != "full-16"]


def solves(data, n, last, name):
    lines = data.splitlines()
    require(len(lines) == 1+2*last, "two stages per step")
    tag, given, value = lines[0].decode().split()
    s = (2*n**3)**(-2/3)
    expected = dict(zip(WEIGHTS, (s/4, s, 1/64, 1/8, 1., 8.)))
    require(tag == "TUBE_WEIGHT_1" and given == name and
            math.isclose(float(value), expected[name], rel_tol=2e-15), "weight")
    table = []
    for i, line in enumerate(lines[1:]):
        step, j, a, b, rhs, residual, it = line.split()
        require((int(step), int(j)) == (1+i//2, i % 2), "solve order")
        record = tuple(map(float, (a, b, rhs, residual))) + (int(it),)
        require(all(map(math.isfinite, record)) and min(record[:3]) > 0
                and 0 <= record[3] <= 1e-9 and record[4] >= 0, "solve diagnostics")
        table.append(record)
    a, b, rhs, residual, iterations = zip(*table)
    return dict(weight=float(value), min_norm=[min(a), min(b)], max_norm=[max(a), max(b)],
                max_rhs=max(rhs), max_residual=max(residual), iterations=sum(iterations))


def frame_hashes(blob, n, times, identity):
    # First 16 doubles per owner are entirely from the reference, including
    # pressure, both potentials, the field and the three divergence measures.
    data = io.BytesIO(blob)
    data.readline(80)
    hashes = []
    for step in times:
        require(data.read(8) == struct.pack("<Q", step), "reference frame index")
        buf = data.read(208*2*n**3)
        require(len(buf) == 208*2*n**3, "reference frame size")
        h = hashlib.sha256()
        for ref, other in struct.iter_unpack("<128s80s", buf):
            h.update(ref)
            if identity or step == 0:
                require(ref[48:] == other, "identity frame")
        hashes.append(h.hexdigest())
    return hashes


def stages(data, seed, rows, identity):
    saved = {row["step"]: row for row in rows}
    previous = seed
    residual = transfer = mean = 0.
    density = pressure = math.inf
    h = hashlib.sha256()
    records = list(frozen.stage_records(data.decode(), max(saved)))
    for line, (step, j, x) in zip(data.splitlines(), records):
        # Exclude only the three shadow diagnostics. Retain the face digest.
        tokens = line.split()
        h.update(b" ".join(tokens[:9]+tokens[12:])+b"\n")
        require(x[9] == x[14] == 0., "stationary geometry")
        transfer = max(transfer, abs(x[3]-previous-x[10])/seed, abs(x[0]-x[3]-x[11])/seed)
        require(transfer <= 1e-11, "reference transfer")
        residual = max(residual, x[15])
        mean = max(mean, max(x[2:9:3])/frozen.SCALE)
        density, pressure = min(density, x[12]), min(pressure, x[13])
        if identity:
            require(x[:3] == x[6:9], "identity stage")
        if j == 1:
            previous = x[0]
            if step in saved:
                for key, i in [("corrected", 0), ("shadow", 6)]:
                    item = saved[step][key]
                    require(abs(item["energy"]-x[i]/seed) < 1e-11 and
                            abs(item["axial"]-x[i+1]/math.sqrt(seed)) < 1e-11, "frame diagnostic")
    return dict(count=2*max(saved), reference_sha256=h.hexdigest(), max_transfer=transfer,
                max_residual=residual, max_mean_over_scale=mean,
                min_density=density, min_pressure=pressure)


def read(folder, case, name):
    n, times = frozen.schedule(case)
    files = {k: (folder/k).read_bytes() for k in FILES}
    data, blob, log = (lzma.decompress(files[k]) for k in FILES)
    initial, rows = frozen.frames(io.BytesIO(blob), n, times)
    archived = json.loads(frozen.old("rectangular/through-32.json"))["cases"][f"fixed-{n}"]
    require(abs(initial/archived["initial_mean_b2"]-1) <= 1e-11, "initial curl energy")
    summary = stages(data, initial, rows, name == "mesh")
    hashes = frame_hashes(blob, n, times, name == "mesh")
    frozen.compare(n, rows)
    # From the shared reader use only the estimates and printed intervals.
    reference, measured = [], []
    for row in rows:
        printed = {k: {p: v[p] for p in ("lower", "estimate", "upper")}
                   for k, v in row.get("figure15", {}).items()}
        reference.append(dict(t=row["time"], budget=row["budget"], published=printed,
                              **row["corrected"]))
        measured.append(dict(frame_sha256=row["frame_sha256"], t=row["time"],
                             gap=row["mean_pair_difference_over_scale"], **row["shadow"]))
    return dict(reference=dict(initial_b2=initial, frames=reference, hashes=hashes,
                               stages=summary["reference_sha256"]),
                checks=summary, frames=measured, solver=solves(log, n, times[-1], name),
                stage_prefix=sha(b"".join(data.splitlines(True)[:8*n])),
                solve_prefix=sha(b"".join(log.splitlines(True)[:8*n+1])),
                files={k: sha(value) for k, value in files.items()})


def group(root, case):
    outcomes = {w: read(root/f"{case}-{w}", case, w) for w in names(case)}
    shared = outcomes["one"]["reference"]
    for entry in outcomes.values():
        require(entry.pop("reference") == shared, "gas, face or reference mismatch")
    return dict(reference=shared, weights=outcomes)


def prefixes(short, full):
    for w, row in full["weights"].items():
        previous = short["weights"][w]
        require(previous["frames"] == row["frames"][:2] and
                all(previous[k] == row[k] for k in ("stage_prefix", "solve_prefix")),
                "different short prefix")


def score(reference, frames):
    require(len(reference) == len(frames), "missing frames")
    result = []
    for r, m in zip(reference, frames):
        require(r["t"] == m["t"], "time mismatch")
        for key, p in r["published"].items():
            y = p["estimate"]
            result.append((abs(m[key]-y) < abs(r[key]-y), p["lower"] <= m[key] <= p["upper"]))
    return result


def compare(groups, name):
    def measure(case):
        current = groups[case]
        reference = current["reference"]["frames"]
        sample = reference if name == "mesh" else current["weights"][name]["frames"]
        return score(reference, sample)

    a, b, full = map(measure, frozen.CASES)
    require((len(a), len(b), len(full)) == (2, 2, 8) and a == full[:2], "printed values")
    unique = full+b
    return dict(both_short_grids=all(v for v, _ in a+b),
                improved=sum(v for v, _ in unique), inside=sum(v for _, v in unique),
                all_improved=all(v for v, _ in unique), count=len(unique))


def receipts(groups):
    manifest = json.loads((HERE/"runs.json").read_bytes())
    runs = manifest["runs"]
    cases = {f"{case}-{w}": info for case, g in groups.items() for w, info in g["weights"].items()}
    require(set(runs) == set(cases) | set(CONTROLS) | set(READERS), "workflow set")
    require(len({v["workflow"] for v in runs.values()}) == len(runs), "repeated workflow")
    for key, v in runs.items():
        lines = v["receipt"].splitlines()
        msg = v["progress"]
        require(lines[-2:] == ["status 0", f"{sha(msg.encode())}  progress"], "progress")
        cpu = 4 if key in cases else 1
        memory = 12 if key.startswith("short-32") else (4 if key in cases else 3)
        require(v["cpu"] == v["threads"] == cpu and v["memory"] == f"{memory}Gi", "resources")
        if key in READERS:
            for f in (HERE/"audit.py", HERE/"test_audit.py", HERE.parent/"frozen/reduce.py"):
                require(f"{sha(f.read_bytes())}  {f.name}" in lines, "reader digest")
            require(f"test_{key} " in msg and "Ran 1 test" in msg and msg.strip().endswith("OK"),
                    "reader control")
            continue
        require(f"{manifest['solver_sha256']}  solver" in lines, "binary")
        test = key if key in CONTROLS[:3] else "weights::"+("trajectory" if key in cases else key)
        require(f"test moving3::frozen_tube::{test} ... ok" in msg and
                "1 passed; 0 failed" in msg, "Rust outcome")
        if key in cases:
            stop, n, w = key.split("-")
            require(f"PAIR_N={n} PAIR_STOP={stop} WEIGHT={w};" in v["args"][-1], "arguments")
            for f, digest in cases[key]["files"].items():
                require(f"{digest}  {f}" in msg.splitlines(), "artifact digest")


def summary(root):
    groups = {case: group(root, case) for case in frozen.CASES}
    receipts(groups)
    prefixes(groups["short-16"], groups["full-16"])
    return dict(groups=groups, comparison={w: compare(groups, w) for w in WEIGHTS})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    result = summary(parser.parse_args().root)
    print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))
