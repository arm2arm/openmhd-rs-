"""Audit synchronized live product-plane blasts and compare matched Cartesian CT data."""

import argparse
from fractions import Fraction
import gzip
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
import struct
import sys
import tarfile
import zlib


HERE = Path(__file__).resolve().parent
CT = "b8b2d3b81710c148686b626055feefd67e20232c33d602f7ba9e07103ac8862d"
CYCLES = {8: 70, 16: 149}
GROUP = {8: "lbl27a", 16: "lbl27b"}
MOTIONS = ("fixed", "planes", "boost")
BOOST = (2., -1., 0.5)
ZERO = (0., 0., 0.)
GAMMA = 5/3
MEAN = (10/math.sqrt(2), 0., 10/math.sqrt(2))
LOCAL = 2.e-11
DIVERGENCE = ("cell_ls", "face_mean", "face_limited")
SHA = re.compile(r"[0-9a-f]{64}")
HEX = re.compile(rb"[0-9a-f]{16}")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def unique(items):
    mapping = dict(items)
    require(len(mapping) == len(items), "duplicate manifest key")
    return mapping


def packet(packed, run):
    removed = run["trailing_lfs_removed"]
    require(run["compression"] == "gzip" and type(removed) is int and removed in (0, 1)
            and sha256(packed).hexdigest() == run["archived_sha256"], "archive hash or encoding")
    raw = gzip.decompress(packed)
    require(sha256(raw + b"\n"*removed).hexdigest() == run["output_sha256"]
            and raw.endswith(b"\n") and b"\r" not in raw and raw.isascii(), "output hash or framing")
    return io.BytesIO(raw)


def receipt(motion, n, run, binary):
    group = "lbl27s" if motion == "seed" else GROUP[n]
    key = f"{motion}-{n}"
    args = ["timeout", "5400", "./solver", "live-blast", motion, str(n), "4"]
    require(run["args"] == args and run["inputs"] == {"solver": binary}
            and run["cpu"] == run["threads"] == 4 and run["memory"] == "8Gi"
            and run["group"] == group and run["return_code"] == 0
            and re.fullmatch(rf"om26-{group}-{key}\.[1-9][0-9]*", run["name"])
            and all(SHA.fullmatch(run[k]) for k in ("command_sha256", "image_sha256")),
            "invocation or solver " + key)
    arch, cores, _, memory = run["resources"]
    require(arch == "x86_64" and int(cores) > 0 and memory == "8589934592", "observed resources " + key)


def number(word):
    require(HEX.fullmatch(word), "noncanonical binary64")
    value, = struct.unpack(">d", bytes.fromhex(word.decode("ascii")))
    require(math.isfinite(value), "nonfinite binary64")
    return value


def integer(word):
    require(re.fullmatch(rb"0|-?[1-9][0-9]*", word), "noncanonical integer")
    return int(word)


def take(stream, prefix, count):
    label = prefix.encode("ascii").split()
    row = stream.readline().split()
    require(row[:len(label)] == label and len(row) == len(label)+count, f"expected {prefix}")
    return row[len(label):]


def checkpoint(stream, label):
    digest = take(stream, label, 1)[0].decode("ascii")
    require(SHA.fullmatch(digest), f"invalid checkpoint {label}")
    return digest


def replay(stream, steps, initial, middle, final):
    require(len({initial, middle, final}) == 3, "checkpoint reuse")
    take(stream, f"RESTART {steps//2} {steps//2} {middle} {final}", 0)


def intervals(n, half):
    require(type(half) is bool and (not half or n == 16), "unregistered blast clock")
    return (32 if half else 16)*n


def timing(stream, n, j, *, half=False):
    start, end, dt, limit, deformation = map(number, take(stream, f"STEP {j}", 5))
    require(start == 0.02*(j-1)/intervals(n, half) and end == 0.02*j/intervals(n, half)
            and dt == end-start and min(dt, limit) > 0 and deformation >= 0, "live clock")
    return dt, limit, deformation


def origin(n):
    return [[(i+0.5)/n for i in range(n)] for _ in range(3)]


def bounds(axis, i):
    """Signed bisectors relative to the generator in its unwrapped chart."""
    x = axis[i]
    left = axis[i-1] - (i == 0)
    right = axis[(i+1) % len(axis)] + (i+1 == len(axis))
    require(left < x < right, "plane crossing")
    return (left-x)/2, (right-x)/2


def width(axis, i):
    a, b = bounds(axis, i)
    return b-a


def displacement(axes, n):
    widths = [[width(axis, i) for i in range(n)] for axis in axes]
    return max(abs(math.prod(f(line) for line in widths)*n**3 - 1.) for f in (min, max))


def motion_step(stream, mode, old, j, dt, deformation):
    n = len(old[0])
    new, frame, errors = [], [], []
    boost = BOOST if mode == "boost" else ZERO
    for axis, line in enumerate(old):
        moved = []
        for i in range(n):
            data = take(stream, f"PLANE {j} {axis} {i}", 6)
            turns = integer(data[0])
            x, y, w, volume, weighted = map(number, data[1:])
            require(x == line[i] and 0 <= y-turns < 1 and volume > 0, "plane continuity or winding")
            expected = 0. if mode == "fixed" else weighted/volume
            errors.extend((abs(w-expected), abs(y-x-dt*w), abs(volume/width(line, i)-1)))
            if j == 1:
                errors.append(abs(weighted/volume - boost[axis]))
            moved.append(y)
            frame.append((y, w, weighted/volume))
        new.append(moved)
    errors.append(abs(displacement(new, n) - deformation))
    return new, frame, max(errors)


def owner(i):
    return f"{303:016x}{i:016x}"


def faces(index, n, box):
    """Six outward local rectangles in the persistent owner chart, even through wraps."""
    result = {}
    for axis in range(3):
        stride = n**axis
        k = index//stride % n
        u, v = (axis+1) % 3, (axis+2) % 3
        for direction in (-1, 1):
            turn, other = divmod(k+direction, n)
            peer = index + stride*(other-k)
            image = tuple(turn if l == axis else 0 for l in range(3))
            vertices = []
            for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
                point = [0.]*3
                point[axis] = box[axis][int(direction > 0)]
                point[u], point[v] = box[u][a], box[v][b]
                vertices.append(point)
            result[owner(peer).encode(), image] = (1 if index < peer else -1, vertices[::direction])
    return result


def polygon(fields, identity, expected, pending, seen):
    require(len(fields) == 21 and fields[:2] == [b"POLYGON", identity] and fields[8] == b"4",
            "expected quadrilateral of current owner")
    handle, sign = map(integer, fields[2:4])
    peer, image = fields[4], tuple(map(integer, fields[5:8]))
    require((peer, image) in expected and 0 <= handle < len(seen) and seen[handle] < 2,
            "unexpected polygon neighbour or face handle")
    outward, corners = expected.pop((peer, image))
    require(sign == outward, "wrong incidence sign")
    if seen[handle]:
        require(pending.pop(handle) == (peer, identity, tuple(-k for k in image)), "unpaired polygon")
    else:
        pending[handle] = identity, peer, image
    seen[handle] += 1
    xyz = list(map(number, fields[9:]))
    return min(max(abs(x - corners[(start+i//3) % 4][i % 3]) for i, x in enumerate(xyz))
               for start in range(4))


def primitive(volume, q, field):
    mass, *momentum, energy = q
    require(volume > 0 and mass > 0 and energy > 0, "nonpositive conserved state")
    heat = math.fsum((energy/volume, -math.fsum(u*u for u in momentum)/(2*mass*volume),
                      -math.fsum(b*b for b in field)/2))
    return mass/volume, (GAMMA-1)*heat


def budget(totals, baseline):
    mass, energy = baseline[0], baseline[4]
    scales = [mass] + [math.sqrt(2*mass*energy)]*3 + [energy]
    return max(abs(a-b)/s for a, b, s in zip(totals, baseline, scales))


def diagnostics(cells):
    rows = list(cells.values())
    volume = math.fsum(row["volume"] for row in rows)

    def integral(f):
        return math.fsum(row["volume"]*f(row) for row in rows)

    totals = [math.fsum(row["conserved"][k] for row in rows) for k in range(5)]
    # Rust's signed differences use the left-to-right f64 sum. Keep the
    # independent fsum totals for all physical budget and endpoint checks.
    ordered = [0.]*5
    for row in rows:
        for k, value in enumerate(row["conserved"]):
            ordered[k] += value
    mean = [integral(lambda r: r["magnetic"][k])/volume for k in range(3)]
    result = dict(volume=volume, totals=totals, ordered=ordered, mean=mean, mean_error=math.dist(mean, MEAN)/10,
                  min_density=min(row["density"] for row in rows),
                  min_pressure=min(row["pressure"] for row in rows),
                  magnetic_energy=integral(lambda r: 0.5*math.fsum(b*b for b in r["magnetic"])))
    raw, scaled = {}, {}
    for i, label in enumerate(DIVERGENCE):
        def ratio(row):
            radius = (3*row["volume"]/(4*math.pi))**(1/3)
            return radius*row["div"][i]/(math.hypot(*row["magnetic"]) + 1e-11)
        raw[label] = math.sqrt(integral(lambda r: r["div"][i]**2)/volume)
        scaled[label] = math.sqrt(integral(lambda r: ratio(r)**2)/volume)
    return dict(result, divergence_rms=raw, dimensionless_divergence_rms=scaled)


def snapshot(stream, n, j, axes, boost, *, half=False):
    start = stream.tell()
    count = n**3
    t, = take(stream, f"C03_SNAPSHOT {j} {count} {3*count}", 1)
    require(number(t) == 0.02*j/intervals(n, half), "wrong snapshot time")
    rows, pending, seen = {}, {}, bytearray(3*count)
    geometry, eos, analytic = 0., 0., 0.
    for i in range(count):
        fields = take(stream, f"CELL {owner(i)}", 27)
        winding = tuple(map(integer, fields[:3]))
        values = list(map(number, fields[3:]))
        point, offset, volume = values[:3], values[3:6], values[6]
        q, a, b = values[7:12], values[12:16], values[16:19]
        rho, pressure, *div = values[19:]
        indices = [i//n**k % n for k in range(3)]
        box = [bounds(line, index) for line, index in zip(axes, indices)]
        expected = faces(i, n, box)
        for _ in range(6):
            error = polygon(stream.readline().split(), owner(i).encode(), expected, pending, seen)
            geometry = max(geometry, error)
        require(not expected and all(0 <= x < 1 for x in point), "missing polygon or unwrapped site")
        geometry = max(geometry, abs(volume/math.prod(hi-lo for lo, hi in box)-1),
                       *(abs(x+w-line[k]) for x, w, line, k in zip(point, winding, axes, indices)),
                       *(abs(y-(lo+hi)/2) for y, (lo, hi) in zip(offset, box)))
        r, p = primitive(volume, q, b)
        eos = max(eos, abs(r-rho), abs(p-pressure))
        if not j:
            center = [(k+0.5)/n for k in indices]
            require(point == center and winding == (0, 0, 0) and volume == 1/count,
                    "changed Cartesian seed")
            hot_pressure = 100. if math.dist(center, (0.5,)*3) < 1/8 else 1.
            target = [1., *boost, hot_pressure/(GAMMA-1) + 50 + math.fsum(v*v for v in boost)/2]
            analytic = max(analytic, *(abs(x/volume-y) for x, y in zip(q, target)),
                           abs(pressure-hot_pressure), math.dist(b, MEAN), *map(abs, a), *map(abs, div))
        rows[owner(i)] = dict(position=point, winding=winding, offset=offset, volume=volume,
                              conserved=q, density=rho, pressure=pressure, magnetic=b, div=div)
    take(stream, f"END_SNAPSHOT {j}", 0)
    require(not pending and seen.count(2) == len(seen), "incomplete face inventory")
    raw = bytes(stream.getbuffer()[start:stream.tell()])
    stats = dict(diagnostics(rows), sha256=sha256(raw).hexdigest(),
                 max_geometry_error=geometry, max_primitive_error=eos,
                 max_analytic_error=analytic if not j else None)
    return rows, raw, stats


def stage(stream, step, name, n, baseline, ordered):
    row = take(stream, f"STAGE {step} {name}", 25)
    iterations, fallback, count = map(integer, row[:3])
    require(iterations >= 0 and 0 <= fallback <= count == 3*n**3, "invalid solve or face counts")
    rhs, residual, gcl, correction, rho, pressure, *values = map(number, row[3:])
    totals, changes, mean, s21 = values[:5], values[5:10], values[10:13], values[13:]
    require(min(rhs, residual, gcl, correction) >= 0 and len(s21) == 3, "invalid stage diagnostics")
    require(all(x-y == d for x, y, d in zip(totals, ordered, changes)),
            "inconsistent signed change from initial lab state")
    return dict(iterations=iterations, fallback=fallback, rhs=rhs, projection=residual, gcl=gcl,
                correction=correction, density=rho, pressure=pressure, totals=totals, changes=changes,
                budget=budget(totals, baseline), mean=mean, mean_error=math.dist(mean, MEAN)/10, s21=s21)


def stage_summary(stages):
    extrema = {key: max(s[key] for s in stages) for key in
               ("rhs", "budget", "mean_error", "projection", "correction", "gcl", "iterations")}
    rho = min(s["density"] for s in stages)
    p = min(s["pressure"] for s in stages)
    valid = {"stage positivity": min(rho, p) > 0, "stage budget": extrema["budget"] <= 1e-10,
             "stage mean field": extrema["mean_error"] <= 1e-9, "stage GCL": extrema["gcl"] <= 1e-12,
             "stage projection": extrema["projection"] <= 1e-9}
    return dict(count=len(stages), maxima=extrema, min_density=rho, min_pressure=p,
                iterations=sum(s["iterations"] for s in stages),
                fallback=sum(s["fallback"] for s in stages),
                s21=[math.fsum(a) for a in zip(*(s["s21"] for s in stages))],
                failed=[k for k, v in valid.items() if not v])


def trajectory(stream, n, mode, initial, *, half=False):
    axes, history = origin(n), []
    families = {"predictor": [], "corrector": []}
    margin, peak, smallest, error = math.inf, 0., math.inf, 0.
    boost = BOOST if mode == "boost" else ZERO
    steps = intervals(n, half)
    for j in range(1, steps+1):
        dt, limit, deformation = timing(stream, n, j, half=half)
        axes, velocities, discrepancy = motion_step(stream, mode, axes, j, dt, deformation)
        margin, peak, error = min(margin, limit/dt), max(peak, deformation), max(error, discrepancy)
        smallest = min(smallest, deformation)
        history.append(velocities)
        for label, stages in families.items():
            stages.append(stage(stream, j, label, n, initial["totals"], initial["ordered"]))
        if j == steps//2:
            middle = checkpoint(stream, f"MID {j}")
    low, high = [], []
    for axis in range(3):
        speeds = [w-boost[axis] for frame in history for _, w, _ in frame[axis*n:(axis+1)*n]]
        low.append(min(speeds))
        high.append(max(speeds))
    summaries = {key: stage_summary(value) for key, value in families.items()}
    failed = [f"{label} {reason}" for label, summary in summaries.items() for reason in summary["failed"]]
    if margin < 1:
        failed.append("CFL")
    if error > LOCAL:
        failed.append("gas plane motion")
    if mode == "fixed":
        if peak != 0 or min(low) != 0 or max(high) != 0 or axes != origin(n):
            failed.append("fixed mesh moved")
    elif not (peak > LOCAL and min(low) < -LOCAL and max(high) > LOCAL):
        failed.append("unresolved gas motion")
    result = dict(steps=steps, min_cfl_over_dt=margin, min_rest_speeds=low, max_rest_speeds=high,
                  peak_deformation=peak, min_deformation=smallest, max_plane_error=error,
                  stages=summaries, failed=failed)
    return result, axes, history, middle, families["corrector"][-1]


def reference(n, endpoint):
    from review_c03_fields import ct_endpoint

    source = HERE.parents[3]/"tests/reference/m2c_c03_initial/ct-blast-conservative-db7f8bffba/evidence.tar.gz"
    raw = source.read_bytes()
    require(sha256(raw).hexdigest() == CT, "changed conservative CT archive")
    label = "endpoint" if endpoint else "initial"
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        member = archive.getmember(f"n{n}/{label}.tab.gz")
        require(member.isfile(), "missing CT table")
        body = archive.extractfile(member).read()
    grid, diagnostics = ct_endpoint(gzip.decompress(body), n, 0.02 if endpoint else 0.,
                                    CYCLES[n] if endpoint else 0)
    return grid, dict(diagnostics, table_sha256=sha256(body).hexdigest())


def common_grid(raw, n, boost, ct):
    import numpy as np
    from review_c03_fields import BLAST, check_fields, difference, statistics
    from review_c03_accuracy import spectrum_l1
    from voronoi_cartesian_remap import unpack_snapshot, project

    cells, time = unpack_snapshot(raw, n)
    original = {owner(i): tuple(Fraction(2*(i//n**axis % n)+1, 2*n) for axis in range(3))
                for i in range(n**3)}
    grid, coverage = project(cells, original, n, n, frame_velocity=tuple(-u for u in boost), time=time)
    check_fields(grid, n)
    ours, theirs = statistics(grid, BLAST), statistics(ct, BLAST)
    signed = {k: v-theirs["integrals"][k] for k, v in ours["integrals"].items()}
    power = spectrum_l1(*(s["resolved_spectrum"]["magnetic_energy_by_shell"] for s in (ours, theirs)), n)
    return grid, dict(coverage=coverage, remapped=ours, ct=theirs, signed_mean_difference=signed,
                      field_l1=difference(grid, ct), spectrum_l1=power,
                      max_component_difference=float(np.max(np.abs(grid-ct))))


def snapshot_checks(stats, tag, failed):
    checks = {"positive": min(stats["min_density"], stats["min_pressure"]) > 0,
              "unit volume": abs(stats["volume"]-1) <= 1e-12,
              "mean field": stats["mean_error"] <= 1e-9,
              "geometry": stats["max_geometry_error"] <= LOCAL,
              "primitive recovery": stats["max_primitive_error"] <= LOCAL}
    failed.extend(f"{tag} {key}" for key, passed in checks.items() if not passed)


def read_case(stream, mode, n, ct_initial, ct_final=None, seed=None, *, half=False):
    """Read each native line once except the separately authenticated remap pass."""
    from review_c03_fields import difference

    require(not half or mode in MOTIONS, "half-step motion")
    steps = 0 if mode == "seed" else intervals(n, half)
    boost = BOOST if mode == "boost" else ZERO
    take(stream, f"LIVE_BLAST_V1 {mode} {n} 4 {steps}", 0)
    hashes = {"initial": checkpoint(stream, "STATE 0")}
    before, initial_bytes, initial = snapshot(stream, n, 0, origin(n), boost, half=half)
    initial_grid, comparison = common_grid(initial_bytes, n, boost, ct_initial)
    initial["max_ct_difference"] = comparison["max_component_difference"]
    initial["remap"] = comparison["coverage"]
    failed = []
    snapshot_checks(initial, "initial", failed)
    if max(initial["max_ct_difference"], initial["max_analytic_error"]) > LOCAL:
        failed.append("initial analytic or CT state")
    if mode in ("fixed", "planes") and initial["sha256"] != seed:
        failed.append("changed native seed")
    result = dict(initial=initial, checkpoints=hashes, steps=steps, failed=failed)
    endpoint, grid, history = None, None, []
    if steps:
        path, axes, history, middle, last = trajectory(stream, n, mode, initial, half=half)
        failed.extend(path.pop("failed"))
        result.update(path)
        hashes["midpoint"] = middle
        hashes["final"] = checkpoint(stream, f"STATE {steps}")
        endpoint, raw, final = snapshot(stream, n, steps, axes, boost, half=half)
        replay(stream, steps, hashes["initial"], middle, hashes["final"])
        snapshot_checks(final, "final", failed)
        final["budget"] = budget(final["totals"], initial["totals"])
        final["last_budget_difference"] = budget(final["totals"], last["totals"])
        final["last_mean_difference"] = math.dist(final["mean"], last["mean"])/10
        final["last_minimum_difference"] = max(abs(last[k]-final["min_"+k]) for k in ("pressure", "density"))
        final["change"] = [q-q0 for q, q0 in zip(final["totals"], initial["totals"])]
        final["magnetic_change"] = final["magnetic_energy"]-initial["magnetic_energy"]
        final["corrector_s21_residual"] = final["magnetic_change"] - math.fsum(path["stages"]["corrector"]["s21"])
        final["normalized_s21_error"] = abs(final["corrector_s21_residual"])/initial["totals"][4]
        checks = {"endpoint budget": max(final["budget"], final["last_budget_difference"]) <= 1e-10,
                  "endpoint mean": final["last_mean_difference"] <= 1e-9,
                  "endpoint extrema": final["last_minimum_difference"] <= LOCAL,
                  "corrector S21 closure": final["normalized_s21_error"] <= 1e-10}
        failed.extend(k for k, valid in checks.items() if not valid)
        grid, ct_comparison = common_grid(raw, n, boost, ct_final)
        result.update(final=final, comparison=ct_comparison, response_l1=difference(grid, initial_grid))
    take(stream, f"END {steps}", 0)
    require(not stream.read(), "trailing live-blast output")
    return result, (before, endpoint, grid, history)


def compare_boost(base, shifted, n, *, half=False):
    from review_c03_boost import compare, scales

    scale = scales(base[0], GAMMA, 10.)
    samples = [compare(base[i], shifted[i], t, BOOST, scale) for i, t in enumerate((0., 0.02))]
    require(len(base[3]) == len(shifted[3]) == intervals(n, half), "paired movement clock")
    path, speeds, means = 0., 0., 0.
    for j, (old, new) in enumerate(zip(base[3], shifted[3]), 1):
        for index, ((x, w, v), (y, u, z)) in enumerate(zip(old, new)):
            b = BOOST[index//n]
            path = max(path, abs(math.fsum((y, -x, -b*(0.02*j/intervals(n, half))))))
            speeds = max(speeds, abs(u-w-b))
            means = max(means, abs(z-v-b))
    maximum = max(m["maximum"] for row in samples for m in row["measures"].values())
    return dict(samples=samples, max_normalized_l1=maximum, max_path_difference=path,
                max_speed_difference=speeds, max_fluid_mean_difference=means,
                passed=maximum <= 1e-8 and all(s["geometry_passed"] for s in samples))


def review(directory, through, *, capture=None):
    # Archive-independent controls import none of the reference stack.
    root, c03 = HERE.parents[3], HERE.parent
    sys.path[:0] = [str(p) for p in (c03, c03/"athena", c03.parent/"alfven",
                                     c03.parent/"advection", root/"scripts", root/"reana")]
    from review_c03_fields import difference

    manifest = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=unique)
    binary = manifest["binaries"]["m2c-c03-initial"]
    require(SHA.fullmatch(binary) and manifest["revision"] == "eb1ad9b794aeb5e72454a9dab3b17a03d3e7c1ab"
            and manifest["profile"] == "release" and manifest["lto"] == "off"
            and manifest["codegen_units"] == 16 and manifest.get("features", []) == [],
            "wrong build or features")
    runs = manifest["runs"]
    by_group = {"lbl27s": {"seed-8", "seed-16"},
                **{group: {f"{m}-{n}" for m in MOTIONS} for n, group in GROUP.items()}}
    for group, keys in by_group.items():
        seen = {key for key, row in runs.items() if row["group"] == group}
        require(not seen or seen == keys, f"partial or unexpected group {group}")
    cases, boosts, failed, ct, motions = {}, {}, {}, {}, {}
    report = dict(through=through, binary=binary, revision=manifest["revision"], ct_archive_sha256=CT,
                  cases=cases, boost=boosts, failed=failed, ct=ct, relative_to_fixed_l1=motions)

    def case(mode, n, cycle_zero, evolved=None):
        key = f"{mode}-{n}"
        run = runs[key]
        receipt(mode, n, run, binary)
        seed = None if mode == "seed" else cases[f"seed-{n}"]["initial"]["sha256"]
        with packet((directory/(key+".txt.gz")).read_bytes(), run) as stream:
            result, data = read_case(stream, mode, n, cycle_zero, evolved, seed)
        if capture is not None and mode != "seed":
            capture[key] = data[2]
        cases[key] = dict(result, output_sha256=run["output_sha256"],
                          archived_sha256=run["archived_sha256"], workflow=run["name"])
        if result["failed"]:
            failed[key] = result["failed"]
        return data

    initial = {}
    for n in GROUP:
        first, identity = reference(n, False)
        initial[n] = first
        ct[str(n)] = dict(initial=identity)
        case("seed", n, first)
    for n in GROUP:
        if through == "seed" or n > int(through):
            break
        final, identity = reference(n, True)
        ct[str(n)]["endpoint"] = identity
        fixed, planes, shifted = [case(m, n, initial[n], final) for m in MOTIONS]
        row = compare_boost(planes, shifted, n)
        boosts[str(n)] = row
        if not row["passed"]:
            failed.setdefault(f"boost-{n}", []).append("joint boost")
        motions[str(n)] = dict(planes=difference(planes[2], fixed[2]),
                               boost=difference(shifted[2], fixed[2]))
        del fixed, planes, shifted
    if through == "16":
        changes = {}
        for mode in MOTIONS:
            a, b = [cases[f"{mode}-{n}"]["comparison"] for n in GROUP]
            changes[mode] = {k: b["field_l1"][k]-v for k, v in a["field_l1"].items()}
            changes[mode]["spectrum_l1"] = b["spectrum_l1"]-a["spectrum_l1"]
        report["fine_minus_coarse_ct_errors"] = changes
    return dict(report, passed=not failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=("seed", "8", "16"), required=True)
    args = parser.parse_args()
    try:
        report = review(args.rows, args.through)
        print(json.dumps(report, indent=2, allow_nan=False, sort_keys=True))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError,
            tarfile.TarError, zlib.error) as error:
        parser.exit(2, f"invalid live-blast evidence: {error}\n")
    raise SystemExit(0 if report["passed"] else 1)
