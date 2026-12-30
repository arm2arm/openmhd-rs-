"""One fixed-path replay of a registered uniform-mass, gas-only collision."""
from collections import Counter
import json
from math import fsum
from pathlib import Path
import sys

import balance
import velocity
from controls import D, U
from piece import Split, TOL, check, observed, reconstruct, save, trial


FIELDS = ("density", "velocity", "heat", "pressure")
METHODS = ("parent", "split")


def fraction(step, rate, i):
    return min(1., max(0., step/(4*rate)-i))


def profile(c, split, f):
    """Integrate absolute errors in unit cell mass across every edge, including exact ties."""
    def fields(s):
        return 1/s.V, s.u, s.e, s.p

    result = {mode: dict.fromkeys(FIELDS, 0.) for mode in METHODS}
    bounds = sorted({0., 1., f, split.f})
    for start, end in zip(bounds, bounds[1:]):
        exact = D if end <= f else U
        candidate = c
        if split.supported:
            candidate = split.down if end <= split.f else split.up
        for mode, state in zip(METHODS, (c, candidate)):
            for name, a, b in zip(FIELDS, fields(state), fields(exact)):
                result[mode][name] += (end-start)*abs(a-b)
    return result


def native_pressures(old, new, h0, h1, dt):
    """Reconstruct the archived velocity-based strain law from the two measured frames."""
    n = len(old)
    widths = [(a+b)/2 for a, b in zip(h0, h1)]
    q = [(a[1]+b[1])/2 for a, b in zip(old, new)]
    speeds = [max(0., q[i]-q[(i+1) % n]) if h0[i] > h1[i] else 0. for i in range(n)]
    rates = [speed/w for speed, w in zip(speeds, widths)]
    pressure = []
    for i, speed in enumerate(speeds):
        common = min(rates[i-1], rates[i], rates[(i+1) % n])
        excess = min(speed, widths[i]*(rates[i]-common)) if common else speed
        stress = excess**2/(n*widths[i])
        p = balance.pressure(old[i][2], h0[i], h1[i], 1/n, dt, artificial=stress)[0]
        check(abs(new[i][2]-old[i][2]+p*(h1[i]-h0[i])) <= 1e-14, "native work")
        pressure.append(p)
    return pressure


def local(cells, i):
    if i == 0:
        return Split("inner boundary")
    return reconstruct(*cells[i-1:i+2])


def frame(old, new, step, rate, side):
    n = len(new)
    dt = 1/(8*n*rate)
    count = 5*n//16
    h0, h1 = balance.widths(old), balance.widths(new)
    pressure = native_pressures(old, new, h0, h1, dt)
    end, mid, indexes = [], [], []
    for i in range(count+1):
        left = n//2+side*i
        right = left+side
        j = min(left, right)
        u0, v0 = (-side*old[z][1] for z in (left, right))
        u1, v1 = (-side*new[z][1] for z in (left, right))
        l, r = (u0+u1)/2, (v0+v1)/2
        indexes.append((j, l, r))
        end.append(observed(n*h1[j], n*new[j][2], u1, v1))
        mid.append(observed(n*(h0[j]+h1[j])/2, n*(new[j][2]+old[j][2])/2, l, r))
    rows = []
    for i in range(count):
        j, l, r = indexes[i]
        f0, f = (fraction(k, rate, i) for k in (step-1, step))
        expected = (f-f0)*(D.e-U.e)/n
        at_end = local(end, i)
        errors = profile(end[i], at_end, f)
        split = local(mid, i)
        p0 = pressure[j]
        p, reason = trial(split, n*h0[j], n*h1[j], n*old[j][2])
        dp = p-p0 if p is not None else 0.
        # Positive pressure sends the inner boundary towards the symmetry plane.
        # In inward-oriented velocity the two impulses have signs + and -.
        impulse = dp*dt
        dh = h1[j]-h0[j]
        heat = -dp*dh
        residual = abs(fsum((l*impulse, -r*impulse, heat)))
        parent = new[j][2]-old[j][2]
        estimate = parent+heat
        check(max(residual, abs(estimate+(p0+dp)*dh)) <= TOL and old[j][2]+estimate > 0,
              "fixed-path audit")
        rows.append(dict(i=i, exact=f, crossing=f>f0, expected=expected, parent=parent,
                         split=estimate, dp=dp, pressure=p0, impulse=impulse, residual=residual,
                         status=reason, midpoint=split.f, profile=errors, end=at_end.reason,
                         fraction=at_end.f, available=mid[i].k, needed=split.needed, used=split.used,
                         closure=max(at_end.closure, split.closure)))
    check(sum(r["crossing"] for r in rows) == 1, "unique transition")
    return dict(step=step, rows=rows)


def measure(frames, n):
    rows = [r for frame in frames for r in frame["rows"]]

    def error(mode):
        return {k: fsum(r["profile"][mode][k]/n for r in rows) for k in FIELDS}

    def work(part):
        group = [r for r in rows if r["crossing"] == part]
        changes = [r for r in group if r["dp"] != 0]
        return dict(count=len(group), changed=len(changes),
                    reasons=Counter(r["status"] for r in group),
                    peak_abs_pressure_change=max(abs(r["dp"]) for r in group),
                    absolute_heat_change=fsum(abs(r["parent"]-r["split"]) for r in group),
                    signed_heat_change=fsum(r["split"]-r["parent"] for r in group),
                    **{mode: fsum(abs(r[mode]-r["expected"]) for r in group) for mode in METHODS})

    check(len(frames) == 32 and len(rows) == 32*5*n//16, "sample count")
    return dict(closure=max(r["closure"] for r in rows), residual=max(r["residual"] for r in rows),
                end=Counter(r["end"] for r in rows), transition=work(True), away=work(False),
                work={mode: fsum(abs(r[mode]-r["expected"]) for r in rows) for mode in METHODS},
                profile={mode: error(mode) for mode in METHODS})


def main(tag):
    _, size, cadence = tag.split("-")
    n, rate = int(size), int(cadence)
    receipts = json.loads(Path("provenance.json").read_bytes())
    job = receipts["runs"][tag]
    check(job["group"] == velocity.GROUP, "original collision")
    text = velocity.packet(Path(tag+".txt.gz").read_bytes(), job, receipts["binaries"]["sheet-force"],
                           n, rate)
    audit, frames = balance.read(text, n, rate, strain=True)
    check(audit["passed"] and audit["pairs"] == 33 and audit["frames"] == 66, "balance")
    details, sides = {}, {}
    for key, side in (("plus", 1), ("minus", -1)):
        times = range(n*rate//32, n*rate+1, n*rate//32)
        samples = [frame(frames[k-1], frames[k], k, rate, side) for k in times]
        details[key] = samples
        result = measure(samples, n)
        sides[key] = result
        print(tag, key, result["work"], "corrected", result["transition"]["changed"],
              "away", result["away"]["changed"], "residual", result["residual"])
    save("frames.json", details)
    save("summary.json", dict(tag=tag, source=job["name"], digest=job["output_sha256"],
                              audit=audit, sides=sides))


if __name__ == "__main__":
    main(sys.argv[1])
