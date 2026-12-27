"""Measure entropy-production radii and calibrate them on the paired collision states."""

import argparse
import gzip
from hashlib import sha256
import importlib.util
import json
import math
from pathlib import Path
import zlib


MANIFEST = "359b4512e8065a88b7465a0a3ef7a121acd172352bf864128078dcdce51a7609"
BALANCE = "1bffc97806394b10db8f94e109585f47c7fef5de0836fc1412962ce449e22f9d"
SIDES = (("left", -1), ("right", 1))
SPEED = 7/8


def require(ok, label):
    if not ok:
        raise ValueError(label)


def measure(edges, weights, sign):
    """Entire material half, from the midplane outward. Weights are layer integrals."""
    edges, weights = tuple(edges), tuple(weights)
    n = len(weights)
    require(type(sign) is int and sign in (-1, 1) and n >= 2 and n % 2 == 0
            and len(edges) == n+1, "invalid side or layer inventory")
    require(all(type(x) in (float, int) and math.isfinite(x) for x in (*edges, *weights))
            and all(b > a for a, b in zip(edges, edges[1:])) and min(weights) >= 0,
            "invalid geometry or entropy production")
    mid = n//2
    require(max(abs(edges[0]), abs(edges[mid]-.5), abs(edges[-1]-1),
                abs(edges[-1]-edges[0]-1)) <= 1e-10, "wrong period or midplane")
    indices = range(mid, n) if sign == 1 else range(mid-1, -1, -1)
    amount = math.fsum(weights[i] for i in indices)
    if amount == 0:
        return dict(amount=0., center=None, rms=None, peak=None)
    layers = [(weights[i]/amount, sign*((edges[i]+edges[i+1])/2-.5), edges[i+1]-edges[i])
              for i in indices]
    require(all(radius >= 0 for _, radius, _ in layers), "layer on wrong side")
    center = math.fsum(w*x for w, x, _ in layers)
    variance = math.fsum(w*((x-center)**2 + h*h/12) for w, x, h in layers)
    # max retains the first largest integral in outward order.
    return dict(amount=amount, center=center, rms=math.sqrt(variance),
                peak=max(indices, key=weights.__getitem__))


def compression_weight(mass, internal, h0, h1, dt):
    """Mass times log entropy ratio, evaluated without subtracting nearly equal states."""
    require(all(math.isfinite(x) and x > 0 for x in (mass, internal, h0, h1, dt)),
            "invalid material state")
    shrink = max(h0-h1, 0.)
    heat = 2*mass/(h0+h1) * (shrink/dt)**2 * shrink
    ratio = (h1/h0)**(1-5/3)
    return mass * math.log1p(2*heat/((1+ratio)*internal))


def fit(times, centers):
    """Free intercept. Preserve undefined samples instead of choosing a new interval."""
    require(len(times) == len(centers) >= 2 and all(map(math.isfinite, times))
            and all(a < b for a, b in zip(times, times[1:])), "speed fit interval")
    if None in centers:
        return None
    require(all(map(math.isfinite, centers)), "nonfinite location")
    t0 = math.fsum(times)/len(times)
    x0 = math.fsum(centers)/len(times)
    slope = (math.fsum((t-t0)*(x-x0) for t, x in zip(times, centers))
             / math.fsum((t-t0)**2 for t in times))
    return dict(speed=slope, intercept=x0-slope*t0)


def pair(old, new, j, dt):
    n = len(old)
    require(len(new) == n and n > 0, "collision pair inventory")
    x0, x1 = [[u[0] for u in frame]+[frame[0][0]+1.] for frame in (old, new)]
    edges = [(x+y)/2 for x, y in zip(x0, x1)]
    weights, changes = [], []
    for i in range(n):
        h0, h1 = x0[i+1]-x0[i], x1[i+1]-x1[i]
        i0, i1 = old[i][2], new[i][2]
        weights.append(compression_weight(1/n, i0, h0, h1, dt))
        changes.append((math.log(i1/i0) + (5/3-1)*math.log(h1/h0))/n)
    t = (j-.5)*dt
    error = math.fsum(weights) - math.fsum(changes)
    require(abs(error) <= 1e-10, "entropy increment on paired collision states")
    result = dict(step=j, time=t, exact_radius=SPEED*t, entropy_error=error)
    for name, sign in SIDES:
        side = measure(edges, weights, sign)
        center = side["center"]
        result[name] = dict(side, center_minus_exact=None if center is None else center-SPEED*t)
    return result


def late(rows, side):
    times = [r["time"] for r in rows]
    sides = [r[side] for r in rows]
    line = fit(times, [r["center"] for r in sides])
    if line is None:
        return None
    error = math.fsum(r["center_minus_exact"]**2 for r in sides)
    return dict(line, speed_minus_exact=line["speed"]-SPEED, position_error_rms=math.sqrt(error/len(rows)),
                mean_width=math.fsum(r["rms"] for r in sides)/len(rows))


def sample(frames, n, rate):
    steps = n*rate
    paired = [1] + [k*(steps//32) for k in range(1, 33)]
    require(set(frames) == {i for j in paired for i in (j-1, j)}
            and all(len(frame) == n for frame in frames.values()), "incomplete collision pairs")
    rows = [pair(frames[j-1], frames[j], j, 1/(8*steps)) for j in paired]
    tail = [row for row in rows if row["step"] >= 3*steps//4]
    require(len(tail) == 9, "speed fit sample count")
    return dict(n=n, rate=rate, pairs=rows, fit_steps=[r["step"] for r in tail],
                late={name: late(tail, name) for name, _ in SIDES})


def calibration(collision_directory: Path) -> dict:
    """Load the retained collision audit only when the caller provides its archive."""
    directory = Path(collision_directory)
    if directory.name == "rows":
        directory = directory.parent
    rows = directory/"rows"
    manifest = (rows/"provenance.json").read_bytes()
    # Keep the exact calibration reader, even after the strain extension.
    source = directory/"balance_da41b153be.py"
    require(sha256(manifest).hexdigest() == MANIFEST and sha256(source.read_bytes()).hexdigest() == BALANCE,
            "changed collision manifest or balance reader")
    spec = importlib.util.spec_from_file_location("collision_balance", source)
    balance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(balance)
    meta = json.loads(manifest)
    binary = meta["binaries"]["sheet-force"]
    cases = {}
    expected = {f"collision-{n}-{r}": (n, r) for n in (64, 128, 256) for r in (16, 32)}
    require({k for k in meta["runs"] if k.startswith("collision-")} == set(expected)
            and {p.name for p in rows.glob("collision-*")} == {k+".txt.gz" for k in expected},
            "collision archive inventory")
    for key, (n, rate) in expected.items():
        job = meta["runs"][key]
        packed = (rows/(key+".txt.gz")).read_bytes()
        require(job["inputs"] == {"solver": binary} and job["return_code"] == 0
                and job["args"] == ["timeout", "1800", "./solver", "collision", str(n), str(rate)]
                and job["compression"] == "gzip" and job["trailing_lfs_removed"] in (0, 1)
                and sha256(packed).hexdigest() == job["archived_sha256"], key+" solver and archive")
        data = gzip.decompress(packed) + b"\n"*job["trailing_lfs_removed"]
        require(sha256(data).hexdigest() == job["output_sha256"], key+" native digest")
        summary, frames = balance.read(data.decode("ascii"), n, rate)
        require(summary["passed"] and summary["pairs"] == 33, key+" mechanical audit")
        cases[key] = dict(sample(frames, n, rate), archived_sha256=job["archived_sha256"],
                          output_sha256=job["output_sha256"])
    return dict(manifest_sha256=MANIFEST, balance_sha256=BALANCE, revision=meta["revision"],
                binary=binary, exact_speed=SPEED, exact_width=0., cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collision_directory", type=Path)
    try:
        print(json.dumps(calibration(parser.parse_args().collision_directory),
                         allow_nan=False, sort_keys=True, indent=2))
    except (ValueError, KeyError, OSError, EOFError, ArithmeticError, zlib.error) as exc:
        parser.exit(2, f"invalid collision calibration: {exc}\n")
