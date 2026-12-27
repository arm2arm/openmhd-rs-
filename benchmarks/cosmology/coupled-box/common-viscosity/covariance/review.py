#!/usr/bin/env python3
"""Compare the time-zero limits of signed archive rates to independently integrated fields."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import covariance as c
from covariance import require


ARCHIVE = Path(__file__).resolve().parents[1]
PIN = "2b348754cbf10591c1219fd1f2e2e0d07ebd86b4c81a367ef55a4d32950d30cf"
KEYS = ("nominal_force", "paired_force", "nominal_power", "work")


def verified(path, digest):
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == digest, f"changed archive: {path.name}")
    return raw


def first_rates(step, ref):
    a, b, opening, dt, closing = step["STEP"]
    n = ref["side"]
    require(a == c.A and dt > 0, "wrong initial epoch")
    rates = {k: [] for k in KEYS}
    max_error = 0.
    for i, (start, after) in enumerate(zip(step["START"], step["AFTER"])):
        m, j = start[:2]
        mass, momentum = after[:2]
        field = step["FIELD0"][i]
        u = i/n
        require(abs(m-ref["mass"][i]) < 1e-14 and abs(j-m*ref["q"][i]) < 1e-14
                and abs(field[3]-c.DM/n) < 1e-14 and abs(field[4]-u-c.shift(u)) < 1e-10
                and abs(field[5]-math.sqrt(a)*c.shift(u)) < 1e-10, "different initial sheet")
        uniform = math.fsum(ref["fields"][s]["uniform_force"][i] for s in ("gas_layers", "dm_points"))
        error = abs(uniform/(a*ref["mass"][i])-field[0])
        max_error = max(max_error, error)
        require(error < 1e-10, f"uniform-target field mismatch at {i}: {error}")
        first = m*opening*field[0]
        nominal = mass*closing*step["FIELD1"][i][0]
        actual = step["KICK"][i][2]
        debit = first*(j+first/2)/m
        power = debit+nominal*(momentum+nominal/2)/mass

        def potential(idx, k):
            return (a*step["FIELD0"][idx][k]+b*step["FIELD1"][idx][k])/2

        left = step["FLUX"][i-1][0]
        right = step["FLUX"][i][0]
        phi = potential(i, 1)
        work = left*(potential(i-1, 2)-phi)+right*(phi-potential(i, 2))
        expected = (debit, nominal, actual, work-debit, work)
        require(max(abs(x-y) for x, y in zip(expected, step["KICK"][i])) < 1e-14
                and abs(work-debit-actual*(momentum+actual/2)/mass) < 1e-14
                and abs(step["FINAL"][i][1]-momentum-actual) < 1e-14
                and abs(mass-m-left+right) < 1e-14, "kick or work mismatch")
        for key, value in zip(KEYS, (first+nominal, first+actual, power, work)):
            rates[key].append(value/dt)
    return dict(dt=dt, rates=rates, max_field_error=max_error)


def extrapolate(coarse, fine):
    """Linear intercept in the measured supercomoving interval, before any norms."""
    dt, half = coarse["dt"], fine["dt"]
    require(0 < half < dt, "clock order")
    result = {}
    for key in KEYS:
        a, b = coarse["rates"][key], fine["rates"][key]
        require(len(a) == len(b) > 0, "inconsistent planes")
        result[key] = [y+(y-x)*half/(dt-half) for x, y in zip(a, b)]
    return result


def compare(reference, rates):
    n = reference["side"]
    fields = reference["fields"]
    continuous = fields["smooth"]
    sampled = {k: [x+y for x, y in zip(fields["gas_layers"][k], fields["dm_points"][k])]
               for k in c.FIELDS}
    meters = {}
    for k in ("force", "power"):
        meters[k] = math.fsum(map(abs, continuous[k]))
        require(meters[k] > 0, "zero normalization")
    planes = []
    for i, q in enumerate(reference["q"]):
        fc, pc, cc = [continuous[k][i] for k in c.FIELDS[:3]]
        fs, ps, cs, f0 = [sampled[k][i] for k in c.FIELDS]
        fn, fp, pn, w = [rates[k][i] for k in KEYS]
        # Distinguish the sampled-source change, the uniform target change,
        # and the difference between the mass-flux work and smooth power.
        row = dict(nominal_force_error=fn-fc, paired_force_error=fp-fc,
                   nominal_minus_uniform_force=fn-f0, paired_minus_nominal_force=fp-fn,
                   sampled_minus_smooth_force=fs-fc, uniform_minus_sampled_force=f0-fs,
                   gas_source_force=fields["gas_layers"]["force"][i]-0.16*fc,
                   dm_source_force=fields["dm_points"]["force"][i]-0.84*fc,
                   gas_source_power=fields["gas_layers"]["power"][i]-0.16*pc,
                   dm_source_power=fields["dm_points"]["power"][i]-0.84*pc,
                   smooth_covariance=cc, sampled_covariance=cs,
                   work_minus_smooth_power=w-pc, work_minus_sampled_power=w-ps,
                   target_power=q*(fs-f0), nominal_remainder=q*f0-pn,
                   paired_remainder=w-q*fp, mismatch=w-pn)
        total = math.fsum(row[k] for k in ("work_minus_sampled_power", "sampled_covariance",
                                           "target_power", "nominal_remainder"))
        require(abs(total-row["mismatch"]) < 1e-14, "power decomposition")
        planes.append(row)
    summary = {}
    for key in planes[0]:
        col = [p[key] for p in planes]
        normal = meters["force" if key.endswith("force") or key.endswith("force_error") else "power"]
        summary[key] = dict(signed=math.fsum(col), left_half=math.fsum(col[:n//2]),
                            relative_l1=math.fsum(map(abs, col))/normal)
    return dict(smooth_l1=meters, summary=summary, planes=planes)


def analyze(ref, archive, parser, pins, policy):
    n = ref["side"]
    clocks = [192, 384, 768, 1536]
    if n == 16:
        clocks.extend((3072, 6144, 12288))
    history = []
    for clock in clocks:
        name = f"{policy}-scaled-{n}-{clock}"
        folder = archive / ("refinement" if clock <= 1536 else "tail")
        raw = verified(folder / f"{name}.visc", pins[name]["ledger_sha256"])
        first = parser(raw.decode(), policy, "scaled", n, clock, stop=clock//192)[0]
        history.append(first_rates(first, ref))
    estimates = [extrapolate(x, y) for x, y in zip(history, history[1:])]
    # 768 and 1536 are the two finest clocks present at every resolution.
    matched = compare(ref, estimates[2])

    def sensitivity(j):
        return {k: math.fsum(abs(x-y) for x, y in zip(estimates[j][k], estimates[j-1][k]))
                / matched["smooth_l1"][k.split("_")[-1] if k != "work" else "power"] for k in KEYS}

    result = dict(clocks=clocks, dt=[r["dt"] for r in history],
                  max_field_error=max(r["max_field_error"] for r in history),
                  matched=matched, matched_sensitivity=sensitivity(2),
                  matched_rates=estimates[2])
    if n == 16:
        result.update(tail=compare(ref, estimates[-1]), tail_sensitivity=sensitivity(-1),
                      tail_rates=estimates[-1])
    return result


def review(directory, archive):
    sys.path.insert(0, str(archive))
    import check_common
    pins = json.loads(verified(archive / "source-split" / "results.json", PIN))["cases"]
    results = {}
    for n in c.SIDES:
        raw = (directory / f"{n}.json").read_bytes()
        ref = json.loads(raw)
        require(ref["side"] == n, "swapped reference")
        c.limits(ref)
        results[str(n)] = dict(sha256=sha256(raw).hexdigest(),
                               **{p: analyze(ref, archive, check_common.parse, pins, p)
                                  for p in ("drift", "linear")})
    return dict(schema="c2-initial-covariance-v1", a=c.A, epsilon=1/16,
                archive_sha256=PIN, source_sha256=c.source_digest(), grids=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    print(json.dumps(review(args.directory, args.archive), indent=2, allow_nan=False))
