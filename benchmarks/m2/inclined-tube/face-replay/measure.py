"""Verify the paired face histories and split accepted changes at the induction target."""
import argparse
import csv
import io
import json
import lzma
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"weights"))
from audit import frame_hashes, frozen, require, sha, stages

MODES = ("shared", "field", "coupled")
HISTORIES = ("drift", *MODES)
FILES = (*frozen.FILES, "flux.txt.xz")
CONTROLS = ("drift_identity", "compact_identity", "first_face", "altered_exchange")
READERS = ("ledger", "damage", "prefix")
PINS = {
    "weights/report.json": "b0e81a156f445db0ada7bf82cd8fdb973b723720b552e17070b06d8dbebe8568",
    "faces/results.json": "aa8011308262a65b8fe73a689ce9b6511ab8dd9a878949ed93119af5c94b29ba",
}


def archived(name):
    data = (HERE.parent/name).read_bytes()
    require(sha(data) == PINS[name], "previous archive")
    return json.loads(data)


def flux_rows(log, count):
    lines = log.splitlines()
    require(len(lines) == count, "missing face stages")
    for i, line in enumerate(lines):
        cols = line.split()
        require(len(cols) == 19 and (int(cols[0]), int(cols[1])) == (1+i//2, i % 2)
                and re.fullmatch(r"[a-f0-9]{64}", cols[2]), "face stage order")
        values = list(map(float, cols[3:]))
        require(all(math.isfinite(x) and x >= 0. for x in values), "face values")
        require(max(values[2:9:3]) <= 1e-9*frozen.SCALE and 0 < values[9] <= 1 and
                values[10] <= 1e-12 and values[11] <= 1e-11 and values[12] <= 1e-9,
                "face bounds")
        yield cols[2], values


def ledger(frames, seed, records):
    """Split both scalar changes at the target. Raw curl is a second accounting."""
    previous = (1., 0.)
    changes = [[], []]
    history = [(1., 0.)]
    for step, (target, raw, final) in enumerate(records, 1):
        next_pair = []
        for j, scale in enumerate((seed, math.sqrt(seed))):
            a, b, c = target[j]/scale, raw[j]/scale, final[j]/scale
            changes[j].append((a-previous[j], c-a, b-previous[j], c-b))
            next_pair.append(c)
        previous = tuple(next_pair)
        history.append(previous)
        if step in frames:
            row = frames[step]
            for j, k in enumerate(("energy", "axial")):
                parts = list(map(math.fsum, zip(*changes[j])))
                require(abs(row[k]-previous[j]) <= 1e-10 and
                        all(abs(history[0][j]+math.fsum(parts[i:i+2])-row[k]) <= 1e-10
                            for i in (0, 2)), "accumulated face budget")
                row[k+"_changes"] = dict(zip(("face", "recovery", "raw", "correction"), parts))
    require(len(history) == max(frames)+1, "incomplete ledger")
    return history


def inspect(root, case, mode):
    n, times = frozen.schedule(case)
    files = {f: (root/f"{case}-{mode}"/f).read_bytes() for f in FILES}
    data, buf, log = (lzma.decompress(files[f]) for f in FILES)
    seed, rows = frozen.frames(io.BytesIO(buf), n, times)
    checks = stages(data, seed, rows, mode == "coupled")
    frames = frame_hashes(buf, n, times, mode == "coupled")
    prior = archived("weights/report.json")["groups"][case]["reference"]
    require(seed == prior["initial_b2"] and frames[0] == prior["hashes"][0], "tube seed")
    if mode != "coupled":
        require(checks["reference_sha256"] == prior["stages"] and frames == prior["hashes"],
                "different Drift trajectory")
    checks["budget"] = max(row["budget"] for row in rows)
    checks["frame_hashes"] = frames
    cells = list(frozen.stage_records(data.decode(), times[-1]))
    faces = list(flux_rows(log.decode(), 2*times[-1]))
    ref_hash = [line.split()[2] for line in data.decode().splitlines()]
    if mode == "coupled":
        require(all(h == ref_hash[i] and a[:3] == a[3:6] and a[6:9] == x[3:6]
                    for i, ((h, a), (_, _, x)) in enumerate(zip(faces, cells))),
                "Compact identity")
    else:
        require(ref_hash[0] != faces[0][0], "unchanged opening faces")
    for j, name in enumerate(("dt_fraction", "pressure_error", "target_error", "residual",
                              "target_change", "target_gap", "reference_gap"), 9):
        checks["max_face_"+name] = max(v[j] for _, v in faces)

    def changes(ref):
        table = {r["step"]: dict(t=r["time"], **r["corrected" if ref else "shadow"]) for r in rows}
        accepted = ((v[:3], x[3:6], x[:3]) if ref else (v[3:6], v[6:9], x[6:9])
                    for (_, j, x), (_, v) in zip(cells, faces) if j)
        history = ledger(table, seed, accepted)
        return list(table.values()), history

    ref_rows, ref_history = changes(True)
    other_rows, other_history = changes(False)
    prefix = {k: sha(b"".join(v.splitlines(True)[:8*n])) for k, v in
              (("stage", data), ("flux", log))}
    prefix["frames"] = [r["frame_sha256"] for r in rows[:2]]
    first = dict(faces=faces[0][0], target=faces[0][1][3:6], raw=faces[0][1][6:9],
                 predictor=cells[0][2][6:9])
    audit = dict(checks=checks, prefix=prefix, first=first,
                 files={k: sha(v) for k, v in files.items()})
    return audit, ref_rows, other_rows, ref_history, other_history


def group(root, case):
    runs, curves, frames = {}, {}, {}
    for mode in MODES:
        trial, ref, shadow, ref_curve, curve = inspect(root, case, mode)
        if mode == "coupled":
            require(ref == shadow and ref_curve == curve, "coupled state ledger")
        else:
            require(frames.setdefault("drift", ref) == ref and
                    curves.setdefault("drift", ref_curve) == ref_curve, "Drift changed")
        frames[mode], curves[mode], runs[mode] = shadow, curve, trial
    require(all(v["first"] == runs["shared"]["first"] for v in runs.values()),
            "inconsistent Compact opening")
    return dict(runs=runs, frames=frames), curves


def prefixes(short, full):
    for mode in MODES:
        require(short["runs"][mode]["prefix"] == full["runs"][mode]["prefix"],
                "different short prefix")
    for mode in HISTORIES:
        require(short["frames"][mode] == full["frames"][mode][:2], "different early samples")


def verify(groups):
    manifest = json.loads((HERE/"runs.json").read_bytes())
    runs = manifest["runs"]
    cases = {f"{case}-{mode}": r for case, g in groups.items() for mode, r in g["runs"].items()}
    require(set(runs) == set(CONTROLS+READERS) | set(cases) and
            len({v["workflow"] for v in runs.values()}) == len(runs), "workflow set")
    for key, v in runs.items():
        lines = v["receipt"].splitlines()
        msg = v["progress"]
        require(lines[-2:] == ["status 0", f"{sha(msg.encode())}  progress"], "progress")
        cpu = 4 if key in cases else 1
        memory = 16 if key.startswith("short-32") else (6 if key in cases else 3)
        require(v["cpu"] == v["threads"] == cpu and v["memory"] == f"{memory}Gi", "resources")
        if key in READERS:
            for f in (HERE/"measure.py", HERE/"test_measure.py", HERE.parent/"weights/audit.py",
                      HERE.parent/"frozen/reduce.py"):
                require(f"{sha(f.read_bytes())}  {f.name}" in lines, "reader digest")
            require(f"test_{key} " in msg and "Ran 1 test" in msg and msg.strip().endswith("OK"),
                    "reader control")
            continue
        require(f"{manifest['solver_sha256']}  solver" in lines, "solver digest")
        test = key if key in CONTROLS else "trajectory"
        require(f"test moving3::frozen_tube::faces::{test} ... ok" in msg and
                "1 passed; 0 failed" in msg, "Rust outcome")
        if key in cases:
            stop, n, mode = key.split("-")
            require(f"PAIR_N={n} PAIR_STOP={stop} FACE_INPUTS={mode};" in v["args"][-1], "arguments")
            for f, digest in cases[key]["files"].items():
                require(f"{digest}  {f}" in msg.splitlines(), "artifact digest")


def compare(groups):
    printed = archived("weights/report.json")["groups"]
    out = {}
    for name in HISTORIES:
        unique = []
        for case in ("short-32", "full-16"):
            rows = groups[case]["frames"]
            for i, paper in enumerate(printed[case]["reference"]["frames"]):
                require(paper["t"] == rows[name][i]["t"], "published time")
                for k, p in paper["published"].items():
                    x, y = rows[name][i][k], p["estimate"]
                    unique.append((case, paper["t"], k, abs(x-y) < abs(rows["drift"][i][k]-y),
                                   p["lower"] <= x <= p["upper"]))
        require(len(unique) == 10, "missing printed value")
        out[name] = dict(improved=sum(v[3] for v in unique),
                         inside=[v[:3] for v in unique if v[4]],
                         short_both={k: all(v[3] for v in unique if v[1] == 1/16 and v[0] == k)
                                     for k in ("short-32", "full-16")})
    return out


def earlier(groups):
    old = archived("faces/results.json")["cases"]["compact-512"]
    require(not old["failed"], "previous Compact")
    history = {r["time"]: r for r in old["history"]}
    rows = groups["full-16"]["frames"]["coupled"][:4]
    return [dict(t=r["t"], energy=r["energy"]-history[r["t"]]["energy_over_initial"],
                 axial=r["axial"]-history[r["t"]]["mean_abs_axial_over_initial_rms"])
            for r in rows]


def summary(root, history):
    groups, curves = {}, {}
    for case in frozen.CASES:
        groups[case], curves[case] = group(root, case)
    verify(groups)
    prefixes(groups["short-16"], groups["full-16"])
    if history:
        with history.open("w") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(["crossings", *(name+"_"+k for name in HISTORIES
                                             for k in ("energy", "axial"))])
            for i in range(0, 1025, 8):
                writer.writerow([i/1024, *(x for name in HISTORIES
                                           for x in curves["full-16"][name][i])])
    return dict(groups=groups, comparison=compare(groups), older_compact_difference=earlier(groups))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--history", type=Path)
    args = parser.parse_args()
    print(json.dumps(summary(args.root, args.history), indent=2, allow_nan=False, sort_keys=True))
