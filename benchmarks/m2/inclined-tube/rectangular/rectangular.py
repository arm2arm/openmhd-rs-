"""Replay the two short rectangular inclined-tube controls using the original reader."""

import argparse
import gzip
from hashlib import sha256
import importlib.util
import io
import json
import math
from pathlib import Path
import re
import zlib

HERE = Path(__file__).resolve().parent
TUBE = HERE.parent
CHECK = HERE / "check.py" if (HERE / "check.py").is_file() else TUBE / "check.py"
ORIGINAL = "9457cbccaa3d2c481579c5ac622767fbf506e77698e456887805b9496da723aa"
MOTIONS = ("fixed", "comoving", "boost")
GROUP = {16: "rct27a", 32: "rct27b"}


def grid(n):
    """Give each resolution its own check.py globals. Never mutate the shared reader."""
    if n not in GROUP:
        raise ValueError("unregistered grid")
    spec = importlib.util.spec_from_file_location(f"tube_{n}", CHECK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.N, module.DT = n, 1 / (64 * n)
    module.COUNT, module.VOLUME = 2 * n**3, 1 / n**3
    # read_case and previous assume the original schedule. We supply both below.
    return module


COARSE, FINE = grid(16), grid(32)
require = COARSE.require


def unique(items):
    mapping = dict(items)
    require(len(items) == len(mapping), "duplicate manifest key")
    return mapping


def packet(packed, run):
    removed = run["trailing_lfs_removed"]
    require(run["compression"] == "gzip" and type(removed) is int and removed in (0, 1)
            and sha256(packed).hexdigest() == run["archived_sha256"], "archive hash or encoding")
    raw = gzip.decompress(packed) + b"\n" * removed
    require(sha256(raw).hexdigest() == run["output_sha256"] and raw.endswith(b"\n")
            and b"\r" not in raw, "native output hash or framing")
    return io.TextIOWrapper(io.BytesIO(raw), encoding="ascii")


def receipt(motion, n, run, binary):
    group = "rct27s" if motion == "seed" else GROUP[n]
    key = f"{motion}-{n}"
    args = ["timeout", "5400", "./solver", "rectangular", motion, str(n), "4"]
    require(run["args"] == args and run["inputs"] == {"solver": binary}
            and run["cpu"] == run["threads"] == 4 and run["memory"] == "12Gi"
            and run["group"] == group and run["return_code"] == 0
            and re.fullmatch(rf"om26-{group}-{key}\.[1-9][0-9]*", run["name"])
            and all(re.fullmatch("[0-9a-f]{64}", run[k]) for k in ("command_sha256", "image_sha256")),
            "invocation or solver " + key)
    arch, cores, _, memory = run["resources"]
    require(arch == "x86_64" and int(cores) > 0 and memory == "12884901888",
            "observed resources " + key)


def previous(g, i, motion):
    """Backward map at t=1/16, with two z widths per transverse width."""
    require(motion in MOTIONS and 0 <= i < g.COUNT, "invalid translation")
    if motion == "comoving":
        return i
    x, y, z = g.position(i)
    shift = g.N // 16
    return g.index(x - shift, y - shift, z - 2*shift)


def fourier(stream, step, stage):
    row = stream.readline().split()
    require(len(row) == 5 and row[:3] == ["F", str(step), str(stage)]
            and re.fullmatch("[0-9]+", row[3]), "missing or malformed F")
    rhs = float(row[4])
    require(math.isfinite(rhs) and rhs >= 0, "invalid F norm")
    return int(row[3]), rhs


def stage_summary(stages, solves):
    require(stages and len(stages) == len(solves) and len(stages) % 2 == 0, "stage inventory")
    density, pressure, mean, gcl, projection = zip(*stages)
    iterations, rhs = zip(*solves)
    active = sum(it == 0 and norm > 1e-30 for it, norm in solves)
    fallback = [{"step": i//2+1, "stage": i % 2, "iterations": it, "rhs_norm": norm}
                for i, (it, norm) in enumerate(solves) if it]
    limits = {
        "positivity": min(density) > 0 and min(pressure) > 0,
        "mean field": min(mean) >= 0 and max(mean) <= 1e-9,
        "geometric conservation": min(gcl) >= 0 and max(gcl) <= 1e-12,
        "projection": min(projection) >= 0 and max(projection) <= 1e-9,
        "active Fourier stage": active > 0,
    }
    return dict(count=len(stages), min_density=min(density), min_pressure=min(pressure),
                max_mean=max(mean), max_gcl=max(gcl), max_projection=max(projection),
                active_zero_iteration_stages=active, max_rhs_norm=max(rhs),
                fallback_stages=len(fallback), iterative_steps=len({f["step"] for f in fallback}),
                iterations=sum(iterations), max_iterations=max(iterations), fallbacks=fallback,
                failed=[name for name, valid in limits.items() if not valid])


def seed_equal(rows, seed):
    # The joint boost changes the initial momentum and energy.
    return len(rows) == len(seed) and all(
        a[:3] == b[:3] and a[9:15] == b[9:15] for a, b in zip(rows, seed))


def difference(rows, original):
    require(rows and len(rows) == len(original), "original frame inventory")
    gas = [max(abs(q[j]-b[j])/q[3] for q, b in zip(rows, original)) for j in range(4, 9)]
    pressure = max(abs(q[18]-b[18]) for q, b in zip(rows, original))
    a, field = [max(math.dist(q[i:i+3], b[i:i+3])/COARSE.FIELD
                    for q, b in zip(rows, original)) for i in (9, 12)]
    return dict(max_conserved_per_volume=gas, max_pressure=pressure, max_a_over_scale=a,
                max_b_over_scale=field, passed=max(*gas, pressure) <= 1e-8 and max(a, field) <= 1e-7)


def read_case(stream, g, motion, seed=None, original=None):
    steps = 0 if motion == "seed" else 4*g.N
    cadence = 8 if g.N == 16 else 64
    require((seed is None) == (steps == 0) and (original is not None) == (g.N == 16),
            "missing or unexpected comparison")
    header = [motion, str(g.N), str(steps)]
    dt, = g.record(stream, ["INCLINED_RECTANGULAR_V1", *header], 1)
    require(dt == g.DT, "registered timestep")
    if original is not None:
        old_dt, = g.record(original, ["INCLINED_TUBE_V1", *header], 1)
        require(old_dt == dt, "original timestep")
    failed, stages, solves, history = [], [], [], []
    for step in range(steps + 1):
        if step:
            for stage in range(2):
                prefix = ["S", str(step), str(stage)]
                stages.append(g.record(stream, prefix, 5))
                solves.append(fourier(stream, step, stage))
                if original is not None:
                    g.record(original, prefix, 5)
            if step % cadence:
                continue
        rows = g.frame(stream, motion, step)
        if not step:
            first = rows
            if steps and not seed_equal(first, seed):
                failed.append("seed positions, A or B")
            initial = g.totals(first)
            b2 = math.fsum(b*b for q in first for b in q[12:15]) / g.COUNT
        sample = dict(**g.measures(rows, initial, step), **g.magnetic(rows, b2))
        if original is not None:
            old = g.frame(original, motion, step)
            if not step:
                if old != first:
                    failed.append("original initial data")
                old_totals = g.totals(old)
            diff = difference(rows, old)
            if not diff["passed"]:
                failed.append(f"original frame {step}")
            sample["original"] = dict(**diff, divergence_rms=g.measures(old, old_totals, step)["divergence_rms"])
        history.append(sample)
    for source in (stream, original):
        if source is not None:
            g.record(source, ["END", str(steps)], 0)
            require(not source.read(), "trailing data")
    if max(sample["budget"] for sample in history) > 1e-10:
        failed.append("budget")
    if max(sample["mean_over_scale"] for sample in history) > 1e-9:
        failed.append("sampled mean")
    continuum = g.FIELD**2 * math.pi * 0.3**2 * math.sqrt(5) / 2
    result = dict(history=history, initial_mean_b2=b2,
                  initial_energy_over_continuum=b2/continuum, failed=failed)
    if steps:
        result["stages"] = stage_summary(stages, solves)
        failed.extend(result["stages"]["failed"])
        result["translated_initial_vector_l1_over_scale"] = math.fsum(
            math.dist(q[12:15], first[previous(g, i, motion)][12:15])
            for i, q in enumerate(rows)) / (g.COUNT*g.FIELD)
    return result, rows


def changes(coarse, fine):
    """Signed differences in measurements at matched initial and final times."""
    c, f = coarse["history"][-1], fine["history"][-1]
    require(c["time"] == f["time"] == 1/16, "unmatched endpoint")
    result = {k: fine[k] - coarse[k] for k in
              ("initial_energy_over_continuum", "translated_initial_vector_l1_over_scale")}
    result.update({k: f[k] - c[k] for k in ("energy_over_initial", "mean_abs_axial_over_initial_rms")})
    result["divergence_rms"] = [y-x for x, y in zip(c["divergence_rms"], f["divergence_rms"])]
    return result


def review(directory, through):
    manifest = json.loads((directory / "provenance.json").read_bytes(), object_pairs_hook=unique)
    binary = manifest["binaries"]["inclined-tube"]
    require(re.fullmatch("[0-9a-f]{64}", binary) and re.fullmatch("[0-9a-f]{40}", manifest["revision"])
            and manifest["profile"] == "release" and manifest["lto"] == "off"
            and manifest["codegen_units"] == 16, "build identity")
    archive = TUBE / "rows"
    raw = (archive / "provenance.json").read_bytes()
    require(sha256(raw).hexdigest() == ORIGINAL, "original manifest digest")
    legacy = json.loads(raw, object_pairs_hook=unique)["runs"]
    require(manifest["features"] == ["moving-mesh/large-geometry-budget"], "geometry capacity")
    first = HERE / "capacity"
    prior = json.loads((first/"provenance.json").read_bytes(), object_pairs_hook=unique)["runs"]["seed-16"]
    with packet((first/"seed-16.txt.gz").read_bytes(), prior) as initial:
        require(initial.read() and manifest["runs"]["seed-16"]["output_sha256"] == prior["output_sha256"],
                "changed initial 16 seed after capacity correction")
    cases, boosts, failed = {}, {}, {}
    report = dict(through=through, binary=binary, revision=manifest["revision"],
                  original_manifest_sha256=ORIGINAL, cases=cases, boost=boosts, failed=failed)

    def case(g, motion, seed=None):
        key = f"{motion}-{g.N}"
        run = manifest["runs"][key]
        receipt(motion, g.N, run, binary)
        stream = packet((directory / (key + ".txt.gz")).read_bytes(), run)
        original = None
        if g.N == 16:
            original = packet((archive / (motion + ".txt.gz")).read_bytes(), legacy[motion])
        try:
            result, endpoint = read_case(stream, g, motion, seed, original)
        except ValueError as exc:
            if str(exc) != "nonpositive primitive":
                raise
            result, endpoint = dict(failed=["nonpositive saved primitive"]), None
        finally:
            stream.close()
            if original is not None:
                original.close()
        cases[key] = dict(result, output_sha256=run["output_sha256"],
                          archived_sha256=run["archived_sha256"], workflow=run["name"])
        if result["failed"]:
            failed[key] = result["failed"]
        return endpoint

    seeds = {g.N: case(g, "seed") for g in (COARSE, FINE)}
    for g in (COARSE, FINE):
        if failed or through == "seed" or g.N > int(through):
            break
        fixed = case(g, "fixed", seeds[g.N])
        case(g, "comoving", seeds[g.N])
        boosted = case(g, "boost", seeds[g.N])
        if fixed is not None and boosted is not None:
            boosts[str(g.N)] = g.boost_errors(fixed, boosted)
            if boosts[str(g.N)]["magnetic_l1_over_scale"] > 1e-3:
                failed[f"boost-{g.N}"] = failed.get(f"boost-{g.N}", []) + ["boost magnetic field"]
        del fixed, boosted
    if through == "32" and all("history" in cases.get(f"{motion}-{n}", {})
                               for n in GROUP for motion in MOTIONS):
        report["fine_minus_coarse"] = {
            motion: changes(cases[motion+"-16"], cases[motion+"-32"]) for motion in MOTIONS}
    return dict(report, passed=not failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", required=True, choices=("seed", "16", "32"))
    options = parser.parse_args()
    try:
        report = review(options.rows, options.through)
        print(json.dumps(report, indent=2, allow_nan=False, sort_keys=True))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError, zlib.error) as exc:
        parser.exit(2, f"invalid rectangular evidence: {exc}\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
