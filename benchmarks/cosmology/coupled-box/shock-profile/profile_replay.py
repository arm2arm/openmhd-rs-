#!/usr/bin/env python3
"""Measure pre-fold entropy and screen archived x profiles for jump information."""

from collections import Counter
import gzip
import json
import math
from pathlib import Path
import sys
from typing import NamedTuple


GAMMA = 5 / 3
MEAN = 0.16 * 3 / (8 * math.pi)
FOLD = 0.4


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Gas(NamedTuple):
    rho: float
    p: float
    k: float
    v: float


def cells(row, n):
    gas = [Gas(*(row[f"{key}_{i}"] for key in ("rho", "pressure", "entropy", "q")))
           for i in range(n)]
    for s in gas:
        require(min(s.rho, s.p, s.k) > 0 and all(map(math.isfinite, s))
                and abs(s.p / s.rho ** GAMMA / s.k - 1) < 1e-10, "invalid gas profile")
    mass = math.fsum(s.rho for s in gas) / n
    require(abs(mass / MEAN - 1) < 1e-10 and abs(mass - row["gas_mass"]) < 1e-10,
            "gas mass")
    return gas


def ratios(gas, start):
    return [s.k / ref.k for s, ref in zip(gas, start)]


def statistics(gas, start):
    ratio = ratios(gas, start)
    m = math.fsum(s.rho for s in gas)
    log = [(s.rho / m) * math.log(k) for s, k in zip(gas, ratio)]
    mid = len(gas) // 2
    floor = min(s.k for s in start) * math.fsum(s.rho ** GAMMA for s in gas)
    return dict(minimum_k=min(ratio), central_k=0.5 * (ratio[mid - 1] + ratio[mid]),
                peak=max(s.rho for s in gas) / MEAN, mean_log_k=math.fsum(log),
                positive=math.fsum(x for x in log if x > 0),
                negative=math.fsum(x for x in log if x < 0),
                below_mass=math.fsum(s.rho / m for s, k in zip(gas, ratio) if k < 1 - 1e-10),
                thermal_ratio=math.fsum(s.p for s in gas) / floor)


def timing(rows, n):
    """Bracket the cold fold and measure the first reversal of the central labels."""
    mid = n // 2
    gap = [r[f"dm_x_{mid + 1}"] - r[f"dm_x_{mid - 1}"] for r in rows]
    scale = [r["a"] for r in rows]
    require(gap[0] > 0 and scale[0] < FOLD < scale[-1]
            and all(a < b for a, b in zip(scale, scale[1:])), "clock or particle order")
    pre = max(i for i, a in enumerate(scale) if a <= FOLD)
    for i, (x, y) in enumerate(zip(gap, gap[1:])):
        if x > 0 >= y:
            return pre, i, scale[i] + (scale[i + 1] - scale[i]) * x / (x - y)
    return pre, None, None


def restriction(gas, start, n):
    """Conserve mass and mass-weighted log K, without merging kinetic energy."""
    width, tail = divmod(len(gas), n)
    require(width >= 1 and not tail and len(gas) == len(start), "unaligned planes")
    result = []
    for i in range(0, len(gas), width):
        group = gas[i:i + width]
        density = math.fsum(s.rho for s in group)
        entropy = math.fsum(s.rho * math.log(s.k / start[i + j].k) for j, s in enumerate(group))
        result.append((density / width, entropy / density))
    return result


def compare(first, second):
    epoch, gas, start = first
    other, finer, initial = second
    require(abs(epoch - other) < 1e-14, "unmatched epochs")
    n = len(gas)
    a, b = restriction(gas, start, n), restriction(finer, initial, n)
    total = math.fsum(m + r for (m, _), (r, _) in zip(a, b))
    return dict(a=epoch, planes=n,
                density_l1=math.fsum(abs(m - r) for (m, _), (r, _) in zip(a, b)) / (n * MEAN),
                log_k_l1=math.fsum((m + r) * abs(x - y) for (m, x), (r, y) in zip(a, b)) / total)


def overlaps(a, b):
    return max(a[0], b[0]) <= min(a[1], b[1]) * (1 + 1e-12)


def jump(downstream, upstream):
    # Independent ranges are deliberately generous. Failure rejects a
    # jump within both sampled ranges. Success need not have a joint root.
    intervals = []
    for d, u in zip(zip(*downstream), zip(*upstream)):
        dl, dh, ul, uh = min(d), max(d), min(u), max(u)
        if dl - uh <= max(dh - dl, uh - ul):
            return dict(reason="no_separated_flanks")
        intervals.append((dl, dh, ul, uh))
    (dl, dh, ul, uh), (pl, ph, tl, th), _, (vl, vh, wl, wh) = intervals
    density = [dl / uh, dh / ul]
    expected = [((GAMMA + 1) * p + GAMMA - 1) / ((GAMMA - 1) * p + GAMMA + 1)
                for p in (pl / th, ph / tl)]
    speed = [(vl - wh) ** 2, (vh - wl) ** 2]
    impulse = [(pl - th) * (1 / uh - 1 / dl), (ph - tl) * (1 / ul - 1 / dh)]
    density_ok, velocity_ok = overlaps(density, expected), overlaps(speed, impulse)
    reason = "possible" if density_ok and velocity_ok else "incompatible_jump"
    return dict(reason=reason, density_ratio=density, predicted_density_ratio=expected,
                velocity_jump_squared=speed, predicted_velocity_jump_squared=impulse,
                density_ok=density_ok, velocity_ok=velocity_ok)


def candidate(gas, sign):
    n = len(gas)
    require(sign in (-1, 1) and n >= 4 and n % 2 == 0, "half-box profile")
    half = gas[n // 2:] if sign == 1 else [s._replace(v=-s.v) for s in gas[n // 2 - 1::-1]]
    drops = [math.log(a.p / b.p) for a, b in zip(half, half[1:])]
    k = drops.index(max(drops)) + 1
    if drops[k - 1] <= 0:
        return dict(reason="no_drop")
    point = dict(face_from_centre=k, x=0.5 + sign * k / n, log_pressure_drop=drops[k - 1])
    if k < 3 or len(half) - k < 3:
        return dict(**point, reason="insufficient_cells")
    return dict(**point, **jump(half[k - 3:k - 1], half[k + 1:k + 3]))


def screen(profiles):
    counts = {"left": Counter(), "right": Counter()}
    both = []
    for step, gas in profiles:
        last = {key: candidate(gas, sign) for key, sign in (("left", -1), ("right", 1))}
        for key, item in last.items():
            counts[key][item["reason"]] += 1
        if all(r["reason"] == "possible" for r in last.values()):
            both.append(step)
    return dict(frames=len(profiles), counts=counts, simultaneous_steps=both, last=last)


def reduce_case(rows, n, count, published, decomposition):
    require(len(rows) == published["thermal_bound"]["last_step"] + 1, "wrong sample count")
    for j, row in enumerate(rows):
        a = 0.25 * 2.5 ** (j / count)
        require(row["step"] == j and all(map(math.isfinite, row.values()))
                and abs(row["a"] - a) < 1e-14 and abs(row["tau"] - 2 * (2 - 1 / math.sqrt(a))) < 1e-13
                and min(row["min_p"], row["min_rho"]) > 0, "clock or accepted state")
    pre, before, reversal = timing(rows, n)
    gas = [cells(r, n) for r in rows]
    initial = gas[0]
    require(max(s.k for s in initial) / min(s.k for s in initial) - 1 < 1e-10, "nonuniform K0")
    metrics = [statistics(s, initial) for s in gas]
    thermal = min(r["thermal_ratio"] for r in metrics)
    require(abs(thermal - published["thermal_bound"]["minimum"]) < 1e-10, "thermal bound")
    first = [ratios(s, initial) for s in gas[:pre + 1]]
    error = max(abs(x - y) for frame in first for x, y in zip(frame, reversed(frame)))
    require(error < 1e-10, "loss of pre-fold reflection")
    worst, t, i = min((values[i], t, i) for t, values in enumerate(first) for i in range(n // 2))

    def parts(step, indices):
        terms = {key: float(math.fsum(data[step, j] for j in indices) / len(indices))
                 for key, data in decomposition.items() if key != "gravity"}
        actual = math.fsum(first[step][j] - 1 for j in indices) / len(indices)
        require(abs(math.fsum(terms.values()) - actual) < 1e-10, "source attribution")
        return terms

    def snapshot(step):
        return dict(a=rows[step]["a"], step=step, **metrics[step])

    finish = published["finish"]
    complete = len(rows) == count + 1
    if complete:
        require(abs(reversal - finish["sheet"]["first_reversal"]) < 1e-10 and
                abs(metrics[-1]["central_k"] - finish["sheet"]["final_entropy_ratio"]) < 1e-10
                and finish["tests"]["heating"] == (metrics[-1]["central_k"] >= 1.05),
                "endpoint heating or reversal changed")
    else:
        require(not finish["passed"] and "pressure" in finish["errors"]["finish"],
                "unrecorded early stop")
    full_minimum = min(x["minimum_k"] for x in metrics)
    require(full_minimum < 1 - 1e-10, "missing historical entropy loss")
    result = dict(pre_fold=snapshot(pre), pre_fold_central_terms=parts(pre, [n // 2 - 1, n // 2]),
                  worst_pre_fold=dict(a=rows[t]["a"], step=t, plane=i, ratio=worst,
                                      **parts(t, [i])),
                  reversal_a=reversal, pre_reversal=snapshot(before) if before is not None else None,
                  last_accepted=snapshot(len(rows) - 1), complete=complete,
                  original_finish_pass=finish["passed"], minimum_k=full_minimum,
                  minimum_thermal_ratio=thermal, original_entropy_loss=True,
                  screen=screen(list(enumerate(gas[pre + 1:], pre + 1))))
    return result, (rows[pre]["a"], gas[pre], initial)


def replay():
    # Keep numerical archive dependencies out of the synthetic preflight.
    import numpy as np
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "slurm"))
    import review_local as old

    pins = json.loads((old.ROOT / "local.json").read_bytes())["archives"]
    report = dict(archives=pins, cases={}, refinement={}, max_mode_change=0., max_closure=0.)
    matched = {}
    modes = np.arange(1, 513)
    spline = old.spline_modes(modes)
    for study in (old.DRIFT, old.LINEAR, old.STUDY):
        folder = old.BASE / study.source[:10]
        raw = (folder / f"{study.name}.json.gz").read_bytes()
        require(old.sha(raw) == pins[study.name], "changed archive")
        packet = json.loads(gzip.decompress(raw))
        summary = json.loads((folder / f"{study.name}-summary.json").read_bytes())
        require(packet["source"] == study.source == summary["source"]
                and packet["cases"].keys() == summary["runs"].keys(), "input inventory")
        for key, case in packet["cases"].items():
            first, count = key.split("-")
            n = 32 if study == old.STUDY else int(first)
            policy = first if n == 32 else ("drift" if study == old.DRIFT else "linear")
            for part in ("stop", "finish"):
                require(old.sha(case["csv"][part].encode()) == case["phases"][part][part + "_csv"],
                        "changed CSV segment")
            rows = old.rows_of(old.join(case["csv"]["stop"], case["csv"]["finish"]))
            coarse, err1 = old.decompose(rows, n, modes[:256], spline[:256])
            full, err2 = old.decompose(rows, n, modes, spline)
            change = max(float(np.max(abs(v - coarse[k]))) for k, v in full.items())
            require(change < 1e-7, "mode sensitivity")
            report["max_mode_change"] = max(report["max_mode_change"], change)
            report["max_closure"] = max(report["max_closure"], *err1.values(), *err2.values())
            result, sample = reduce_case(rows, n, int(count), summary["runs"][key], full)
            report["cases"][f"{policy}-{n}-{count}"] = result
            matched[policy, n, int(count)] = sample
    require(len(matched) == 12, "incomplete comparisons")
    for (policy, n, count), sample in matched.items():
        for axis, pair in (("space", (policy, 2 * n, count)), ("clock", (policy, n, 2 * count))):
            if pair in matched:
                report["refinement"][f"{axis}-{policy}-{n}-{count}"] = compare(sample, matched[pair])
    return report


if __name__ == "__main__":
    print(json.dumps(replay(), sort_keys=True, indent=2, allow_nan=False))
