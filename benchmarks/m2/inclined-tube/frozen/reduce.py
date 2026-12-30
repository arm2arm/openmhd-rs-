"""Reduce paired fixed-tube outputs. Uses only Python's standard library."""
import argparse
import array
import csv
import hashlib
import json
import lzma
import math
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
SCALE = 1e-3
FILES = ("stages.txt.xz", "pairs.bin.xz")
CASES = ("short-16", "short-32", "full-16")
PINS = {
    "transport/comparison.json": "4e830318f2dd82012dac4747b5b0ba9a590a73511b854c710600ad5cd2fcaa4c",
    "rectangular/through-32.json": "2933819153e696b05a8dee94000af39a1e9723f600232290689d20d2936eaba5",
    "figure-15/readings.csv": "5b57f964b6b3d7b2e8aeb1d3828b919640145ae91304a7b011d20979f41fe328",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def old(name):
    data = (HERE.parent/name).read_bytes()
    require(sha(data) == PINS[name], name)
    return data


def schedule(key):
    require(key in CASES, "unregistered pair")
    stop, grid = key.split("-")
    n = int(grid)
    return n, [0, 4*n] + ([16*n, 32*n, 48*n, 64*n] if stop == "full" else [])


def source_owner(index, n, shift):
    return ((index % n-shift) % n + n*((index//n-shift) % n)
            + n*n*((index//(n*n)-2*shift) % (2*n)))


def b2(field):
    return math.fsum(x*x for axis in field for x in axis)/len(field[0])


def magnetic(field, div, initial, n, step):
    count = 2*n**3
    shift, remainder = divmod(step, 64)
    require(not remainder, "nonintegral shift")
    baseline = b2(initial)
    mean = math.hypot(*map(math.fsum, field))/count/SCALE
    require(mean <= 1e-9, "mean field")
    distance = math.fsum(
        math.dist(b, tuple(axis[source_owner(i, n, shift)] for axis in initial))
        for i, b in enumerate(zip(*field)))
    axial = math.fsum(abs(2*z-x) for x, z in zip(field[0], field[2]))
    return dict(energy=b2(field)/baseline, axial=axial/count/math.sqrt(5*baseline),
                mean_over_scale=mean, translation=distance/count/SCALE,
                divergence_rms=[math.sqrt(math.fsum(y*y for y in x)/count) for x in div])


def frames(raw, n, times):
    count = 2*n**3
    volume = 1/n**3
    require(raw.readline(80) == f"PAIRED_TUBE_1 {n}\n".encode(), "pair header")
    rows = []
    for step in times:
        require(raw.read(8) == struct.pack("<Q", step), "frame index")
        buf = raw.read(26*8*count)
        require(len(buf) == 26*8*count, "short frame")
        data = array.array("d")
        data.frombytes(buf)
        if sys.byteorder != "little":
            data.byteswap()
        require(all(map(math.isfinite, data)), "nonfinite frame")
        # Conserved integrals, p, then (A, phi, B, div) twice.
        c = [data[k::26] for k in range(26)]
        require(min(c[0]) > 0. and min(c[5]) > 0., "nonpositive reference")
        totals = list(map(math.fsum, c[:5]))
        if step == 0:
            initial = c[10:13]
            start = totals
            scales = [start[0], *([math.sqrt(2*start[0]*start[4])]*3), start[4]]
            require(c[6:16] == c[16:26], "different seeds")
            for axis, value in zip(c[:4], (1., 1., 1., 2.)):
                require(min(axis) == max(axis) == value*volume, "wrong initial gas")
            require(max(abs(p-1) for p in c[5]) <= 1e-12, "initial pressure")
        budget = max(abs(x-y)/s for x, y, s in zip(totals, start, scales))
        require(budget <= 1e-10, "conserved totals")
        on = magnetic(c[10:13], c[13:16], initial, n, step)
        off = magnetic(c[20:23], c[23:26], initial, n, step)
        gap = math.fsum(math.dist(x, y) for x, y in zip(zip(*c[10:13]), zip(*c[20:23])))
        require(step or gap == 0., "initial mismatch")
        rows.append(dict(step=step, time=step/(64*n), frame_sha256=sha(buf),
                         budget=budget, corrected=on, shadow=off,
                         mean_pair_difference_over_scale=gap/count/SCALE))
    require(raw.read(1) == b"", "trailing frame data")
    return b2(initial), rows


def stage_records(text, end):
    lines = text.splitlines()
    require(len(lines) == 2*end, "stage count")
    for i, line in enumerate(lines):
        cols = line.split()
        require(len(cols) == 20 and int(cols[0]) == i//2+1 and int(cols[1]) == i % 2,
                f"stage order or column count at row {i}")
        require(re.fullmatch(r"[a-f0-9]{64}", cols[2]), "face digest")
        x = list(map(float, cols[3:]))
        require(all(map(math.isfinite, x)) and min(x[:9]) >= 0., "stage data")
        require(min(x[12:14]) > 0. and 0 <= x[14] <= 1e-12 and
                0 <= x[15] <= 1e-9 and x[16].is_integer() and x[16] >= 0., "coupled bounds")
        require(max(x[2:9:3]) <= 1e-9*SCALE, "stage mean field")
        yield int(cols[0]), int(cols[1]), x


def stages(text, n, seed, snapshots):
    last = snapshots[-1]["step"]
    require(n in (16, 32) and 0 < last <= 64*n, "trajectory grid or duration")
    saved = {row["step"]: row for row in snapshots}
    max_transfer = max_mean = max_residual = max_gcl = 0.
    density = pressure = math.inf
    previous = seed
    raw, correction, samples = [], [], []
    iterations = 0
    for step, j, x in stage_records(text, last):
        # The two stage reports both start at the last accepted field.
        defect = max(abs(x[9]), abs(x[3]-previous-x[10]), abs(x[0]-x[3]-x[11]))/seed
        require(defect <= 1e-10, f"transfer {step}/{j}")
        max_transfer = max(max_transfer, defect)
        density, pressure = min(density, x[12]), min(pressure, x[13])
        max_gcl, max_residual = max(max_gcl, x[14]), max(max_residual, x[15])
        max_mean = max(max_mean, max(x[2:9:3])/SCALE)
        iterations += int(x[16])
        if j == 0:
            if step == 1:
                require(x[3:6] == x[6:9], "first raw predictor")
                first = dict(corrected_energy=x[0]/seed, raw_energy=x[3]/seed,
                             corrected_axial=x[1]/math.sqrt(seed), raw_axial=x[4]/math.sqrt(seed))
            continue
        previous = x[0]
        raw.append(x[10]/seed)
        correction.append(x[11]/seed)
        values = [x[k]/(math.sqrt(seed) if k % 3 else seed) for k in (0, 1, 3, 4, 6, 7)]
        if step == 1 or step % max(1, last//64) == 0:
            samples.append([step, *values])
        if step in saved:
            row = saved[step]
            for tag, idx in (("corrected", 0), ("shadow", 4)):
                require(abs(row[tag]["energy"]-values[idx]) < 1e-10 and
                        abs(row[tag]["axial"]-values[idx+1]) < 1e-10, "frame and stage")
            row["local_raw"] = dict(energy=values[2], axial=values[3])
            row["sum_raw"] = math.fsum(raw)
            row["sum_correction"] = math.fsum(correction)
            row["energy_gap"] = row["corrected"]["energy"]-row["shadow"]["energy"]
            require(abs(1+row["sum_raw"]+row["sum_correction"]-values[0]) <= 1e-10,
                    "accumulated energy")
    return dict(count=2*last, min_density=density, min_pressure=pressure, max_gcl=max_gcl,
                max_residual=max_residual, max_mean_over_scale=max_mean, iterations=iterations,
                max_transfer_residual=max_transfer, first_predictor=first, samples=samples)

def compare(n, rows):
    archived = json.loads(old("rectangular/through-32.json"))["cases"][f"fixed-{n}"]
    require(not archived["failed"], "failed reference")
    metrics = {"energy": "energy_over_initial", "axial": "mean_abs_axial_over_initial_rms"}
    for index in (0, 1):
        previous = archived["history"][0 if not index else -1]
        row = rows[index]
        require(row["time"] == previous["time"], "time mismatch")
        row["reference_difference"] = {k: row["corrected"][k]-previous[v] for k, v in metrics.items()}
        require(max(map(abs, row["reference_difference"].values())) <= 1e-11, "coupled archive")
    previous = json.loads(old("transport/comparison.json"))["endpoints"]
    readings = list(csv.DictReader(old("figure-15/readings.csv").decode().splitlines()))
    for row in rows[1:]:
        time = row["time"]
        if time in (1/16, 1):
            ref = previous[f"{'short' if time == 1/16 else 'full'}-{n}"]
            row["prescribed_velocity"] = {k: ref["passive"][v] for k, v in metrics.items()}
            if time == 1:
                row["iterative_difference"] = {
                    k: row["corrected"][k]-ref["coupled"][v] for k, v in metrics.items()}
        published = {}
        for p in readings:
            if p["mesh"] != "fixed" or int(p["N"]) != n or float(p["t"]) != time:
                continue
            k = {"B2": "energy", "Bz": "axial"}[p["panel"]]
            low, y, high = map(float, (p["lower_stroke"], p["estimate"], p["upper_stroke"]))
            on, off = row["corrected"][k], row["shadow"][k]
            published[k] = dict(estimate=y, lower=low, upper=high,
                                closer_without=abs(off-y) < abs(on-y),
                                corrected_inside=low <= on <= high, shadow_inside=low <= off <= high)
        row["figure15"] = published
        if len(published) == 2:
            row["both_closer_without"] = all(p["closer_without"] for p in published.values())


def reduce_pair(folder, key):
    n, times = schedule(key)
    with lzma.open(folder/"pairs.bin.xz", "rb") as f:
        initial, rows = frames(f, n, times)
    archived = json.loads(old("rectangular/through-32.json"))["cases"][f"fixed-{n}"]
    require(abs(initial/archived["initial_mean_b2"]-1) <= 1e-11, "initial curl energy")
    raw = lzma.decompress((folder/"stages.txt.xz").read_bytes())
    summary = stages(raw.decode(), n, initial, rows)
    compare(n, rows)
    prefix = b"".join(raw.splitlines(keepends=True)[:8*n])
    return dict(n=n, initial_b2=initial, frames=rows, stages=summary,
                short_stage_sha256=sha(prefix),
                files={k: sha((folder/k).read_bytes()) for k in FILES})


def verify_prefix(short, full):
    require(short["short_stage_sha256"] == full["short_stage_sha256"] and
            short["frames"] == full["frames"][:2], "different short prefix")


def verify_receipts():
    manifest = json.loads((HERE/"runs.json").read_bytes())
    runs = manifest["runs"]
    controls = {"identity", "no_increment", "reject_face_change"}
    reader = {"budget", "damage", "alignment"}
    require(runs.keys() == controls | reader | set(CASES), "missing or extra run")
    require(len({v["workflow"] for v in runs.values()}) == len(runs), "repeated workflow")
    for key, v in runs.items():
        if key in reader:
            p = v["progress"]
            lines = v["receipt"].splitlines()
            for file in ("reduce.py", "test_reduce.py"):
                require(f"{sha((HERE/file).read_bytes())}  {file}" in lines, "reader digest")
            require(f"test_{key} " in p and "Ran 1 test" in p and p.strip().endswith("OK")
                    and lines[-2:] == ["status 0", f"{sha(p.encode())}  progress"], "reader control")
            continue
        name = "trajectory" if key in CASES else key
        threads = 1 if key in controls else 4
        memory = 3 if key in controls else (12 if key == "short-32" else 4)
        require(v["cpu"] == v["threads"] == threads and v["memory"] == f"{memory}Gi",
                "wrong resources")
        p = v["progress"]
        require(f"test moving3::frozen_tube::{name} ... ok" in p and
                "1 passed; 0 failed" in p, "test outcome")
        receipt = v["receipt"].splitlines()
        require(f"{manifest['solver_sha256']}  solver" in receipt and
                receipt[-2:] == ["status 0", f"{sha(p.encode())}  progress"], "receipt")
        if key in CASES:
            n, _ = schedule(key)
            require(f"PAIR_N={n} PAIR_STOP={key.split('-')[0]}" in v["args"][-1], "arguments")
    return runs


def summary(root):
    runs = verify_receipts()
    out = {}
    for key in CASES:
        case = reduce_pair(root/key, key)
        for file, digest in case["files"].items():
            require(f"{digest}  {file}" in runs[key]["progress"].splitlines(), "artifact digest")
        out[key] = case
    verify_prefix(out["short-16"], out["full-16"])
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="directory with one subdirectory per pair")
    result = summary(parser.parse_args().root)
    print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))
