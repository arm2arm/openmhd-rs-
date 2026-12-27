"""Compare softening changes on every particle against independent radial quadrature."""

import argparse
import csv
import gzip
import io
import json
import math
from pathlib import Path

from softening_case import BINARY, CASES, REVISION, SIZE, SOURCE, arguments, sha


HERE = Path(__file__).resolve().parent
G = 43.0187083681447
BOX = 100.0
N = 64**3
PAIRS = (("eps005", "eps010"), ("eps010", "eps020"), ("eps005", "eps020"))
ZERO = (0., 0., 0.)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def receipt(key, body, run=None):
    item = json.loads(body)
    require(item["case"] == key and item["binary"] == BINARY and item["initial"] == SOURCE
            and item["revision"] == REVISION and item["command"] == arguments(key),
            f"{key}: wrong release, snapshot or command")
    for field in ("raw", "packet"):
        require(len(item[field]) == 64 and all(c in "0123456789abcdef" for c in item[field]),
                f"{key}: invalid {field} digest")
    if run is not None:
        driver = sha((HERE / "softening_case.py").read_bytes())
        require(run["args"] == ["python3", "-B", "softening_case.py", key]
                and run["inputs"] == {"solver": BINARY, "initial.csv": SOURCE,
                                      "softening_case.py": driver}
                and run["cpu"] == run["threads"] == 8 and run["memory"] == "20Gi"
                and run["return_code"] == 0 and run["archived_sha256"] == sha(body)
                and run["output_sha256"] == sha(body + b"\n" * run["trailing_lfs_removed"]),
                f"{key}: receipt or archive mismatch")
    return item


def snapshot(raw):
    require(len(raw) == SIZE and sha(raw) == SOURCE, "wrong initial snapshot")
    rows = csv.reader(io.StringIO(raw.decode("ascii")))
    require(next(rows) == "id,mass,x,y,z,vx,vy,vz,qx,qy,qz".split(","), "snapshot columns")
    particles = []
    for row in rows:
        number = int(row[0])
        mass, x, y, z, *velocity = map(float, row[1:])
        require(len(row) == 11 and number == len(particles) + 1 and math.isfinite(mass)
                and mass > 0 and (not particles or mass == particles[0][1])
                and all(0 <= u < BOX for u in (x, y, z))
                and all(math.isfinite(u) for u in velocity) and velocity[:3] == velocity[3:],
                "invalid particle, ID ordering or momentum at a=1")
        particles.append((number, mass, (x, y, z)))
    require(len(particles) == N, "incomplete catalogue")
    return particles


def field(raw, particles):
    rows = csv.reader(io.StringIO(raw.decode("ascii")))
    require(next(rows, None) == "id,mass,x,y,z,gx,gy,gz".split(","), "force columns")
    forces = []
    for row in rows:
        require(len(row) == 8 and len(forces) < len(particles), "force row inventory")
        number, mass, x = particles[len(forces)]
        require(int(row[0]) == number and float(row[1]) == mass
                and tuple(map(float, row[2:5])) == x, "ID, mass or unshifted position mismatch")
        force = tuple(map(float, row[5:]))
        require(all(math.isfinite(v) for v in force), "nonfinite acceleration")
        forces.append(force)
    require(len(forces) == len(particles), "missing force row")
    return forces


def enclosed(q):
    """Integrate 4 pi r² times the normalized cubic spline, independently of Rust."""
    require(math.isfinite(q) and q >= 0, "invalid support radius")
    if q >= 1:
        return 1.
    # Three-node Gauss-Legendre integrates a quintic exactly on either piece.
    def integral(a, b):
        middle, half = (b + a) / 2, (b - a) / 2
        offset = math.sqrt(3 / 5) * half

        def radial(x):
            w = 1 - 6*x*x + 6*x**3 if x <= 0.5 else 2*(1 - x)**3
            return 32 * x*x * w

        return half * (5*radial(middle - offset) + 8*radial(middle) + 5*radial(middle + offset)) / 9

    return integral(0., q) if q <= 0.5 else 1 - integral(q, 1.)


def neighbours(particles, support, box=BOX):
    """Periodic sparse bins at least as wide as support. Visit each unordered pair once."""
    side = math.floor(box / support)
    require(side >= 3, "need distinct neighbouring bins")
    index = {}
    for i, (_, _, x) in enumerate(particles):
        cell = tuple(min(side - 1, int(u * side / box)) for u in x)
        a, b, c = cell
        for da in (-1, 0, 1):
            for db in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    key = ((a + da) % side, (b + db) % side, (c + dc) % side)
                    for j in index.get(key, ()):
                        y = particles[j][2]
                        delta = [u - v for u, v in zip(x, y)]
                        d = tuple(u - box * round(u / box) for u in delta)
                        r = math.hypot(*d)
                        require(r > 0, "coincident distinct particles")
                        if r < support:
                            yield i, j, d, r
        index.setdefault(cell, []).append(i)


def correction(particles, pairs, fine, coarse):
    """Small-epsilon force minus large-epsilon force on every affected target."""
    require(0 < fine < coarse, "softenings out of order")
    change = {}
    count = 0
    for i, j, d, r in pairs:
        if r >= 2.8 * coarse:
            continue
        count += 1
        response = enclosed(r / (2.8 * fine)) - enclosed(r / (2.8 * coarse))
        factor = -G * response / r**3
        first = change.setdefault(i, [0., 0., 0.])
        second = change.setdefault(j, [0., 0., 0.])
        for k, x in enumerate(d):
            first[k] += factor * particles[j][1] * x
            second[k] -= factor * particles[i][1] * x
    return count, change


def norm2(x):
    return sum(u*u for u in x)


def balance(particles, values):
    require(len(particles) == len(values), "force inventory")
    net = [math.fsum(p[1] * v[k] for p, v in zip(particles, values)) for k in range(3)]
    total = math.fsum(p[1] * math.hypot(*v) for p, v in zip(particles, values))
    require(total > 0 and math.isfinite(total), "empty or nonfinite field")
    return math.hypot(*net) / total


def compare(particles, small, large, reference):
    require(len(particles) == len(small) == len(large) and 0 < len(reference) < len(particles),
            "require complete fields and particles inside and outside support")
    inactive = 0
    error, signal, observed, amplitude, projection = [], [], [], [], []
    for i, (_, mass, _) in enumerate(particles):
        amplitude.append(mass * norm2(large[i]))
        if i not in reference:
            inactive += int(small[i] != large[i])
            continue
        delta = [u - v for u, v in zip(small[i], large[i])]
        expected = reference[i]
        error.append(mass * norm2([u - v for u, v in zip(delta, expected)]))
        signal.append(mass * norm2(expected))
        observed.append(mass * norm2(delta))
        projection.append(mass * sum(u*v for u, v in zip(delta, expected)))
    exact = math.fsum(signal)
    baseline = math.fsum(amplitude)
    measured = math.fsum(observed)
    require(exact > 0 and baseline > 0, "no reference acceleration or softening response")
    # Masses are equal in the pinned snapshot. Use a single force scale, since
    # individual acceleration changes can vanish through local cancellation.
    change = sorted(math.sqrt(x * len(particles) / baseline) for x in observed)
    quantiles = {label: change[math.ceil(q * len(change)) - 1] for label, q in
                 (("p50", 0.5), ("p99", 0.99), ("p999", 0.999), ("maximum", 1.))}
    return dict(affected=len(reference), changed_outside=inactive,
                relative_rms_error=math.sqrt(math.fsum(error) / exact),
                relative_peak_error=math.sqrt(max(error) / max(signal)),
                response=math.fsum(projection) / exact,
                relative_force_change=math.sqrt(measured / baseline),
                affected_change_over_total_rms=quantiles)


def verdict(result):
    checks = {key + "_net": 0 <= v < 1e-11 for key, v in result["net"].items()}
    for key, row in result["comparisons"].items():
        checks[key + "_support"] = (row["pairs"] > 0 and 0 < row["affected"] < N
                                     and row["changed_outside"] == 0)
        checks[key + "_rms"] = 0 <= row["relative_rms_error"] < 1e-10
        checks[key + "_peak"] = 0 <= row["relative_peak_error"] < 1e-10
    return checks


def review(initial, logs, native):
    particles = snapshot(initial.read_bytes())
    manifest = logs / "provenance.json"
    runs = json.loads(manifest.read_bytes())["runs"] if manifest.is_file() else None
    rows, forces, net = {}, {}, {}
    for key in CASES:
        row = receipt(key, (logs / (key + ".txt")).read_bytes(), runs[key] if runs else None)
        packet = (native / (key + ".csv.gz")).read_bytes()
        require(sha(packet) == row["packet"], f"{key}: packet digest")
        raw = gzip.decompress(packet)
        require(sha(raw) == row["raw"], f"{key}: force CSV digest")
        rows[key] = row
        forces[key] = field(raw, particles)
        net[key] = balance(particles, forces[key])
        del packet, raw
    pairs = list(neighbours(particles, 2.8 * max(map(float, CASES.values()))))
    comparisons = {}
    for a, b in PAIRS:
        count, change = correction(particles, pairs, float(CASES[a]), float(CASES[b]))
        metrics = compare(particles, forces[a], forces[b], change)
        comparisons[a + "_minus_" + b] = dict(pairs=count, **metrics)
    result = dict(schema="c1-late-spline-difference-v1", particles=N, length=BOX, gravity=G,
                  scale_factor=1, mesh=512, driver=sha((HERE / "softening_case.py").read_bytes()),
                  reader=sha(Path(__file__).read_bytes()), cases=rows, net=net,
                  comparisons=comparisons)
    result["checks"] = verdict(result)
    result["passed"] = all(result["checks"].values())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial", type=Path)
    parser.add_argument("logs", type=Path)
    parser.add_argument("native", type=Path)
    args = parser.parse_args()
    measured = review(args.initial, args.logs, args.native)
    print(json.dumps(measured, allow_nan=False, sort_keys=True, indent=2))
    if not measured["passed"]:
        raise SystemExit(1)
