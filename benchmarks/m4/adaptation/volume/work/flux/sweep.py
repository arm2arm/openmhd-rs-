"""Integrate the moving slabs in the registered wave, then vary both spacings."""
import argparse
import gzip
import json
from math import cos, fsum, isclose, pi, sin, tau

from audit import DATA, H, LEVELS, METHODS, MOTIONS, SOURCE, Audit, Trace, average, require, sha
from modes import DX, N, V, gather, interp, point, shift, xyz

SIZES = (4, 8, 16, 32)
SPEED = 1/8
TOLERANCE = 1e-12


def slab_means(grid, left, right):
    """The swept slabs stay inside single CIC bricks. Midpoint integration is exact."""
    require(0 <= left <= right <= DX, "slab crosses a grid break")
    result = []
    for i in range(N):
        x, y, z = xyz(i)
        center = [(x+1)*DX+(left+right)*.5, (y+.5)*DX, (z+.5)*DX]
        result.append(gather(point(center), grid))
    return result


def compare_trace(raw, result):
    motion, rule = result["case"].split("-")
    n = result["level"]
    dt = H/n
    speed = SPEED if motion == "drift" else 0.
    require(sha(raw.encode("ascii")) == result["trace"], "raw record")
    record, audit = Trace(raw, n), Audit()
    record.take("WAVE")
    record.endpoint(0, dt)
    errors = []
    require(len(result["intervals"]) == 2*n, "gravity intervals")
    for k, expected in enumerate(result["intervals"]):
        a, b = [record.sample(audit, k, phase, dt, speed, rule) for phase in (0, 1)]
        _, faces = record.transfer(audit, k, dt, speed)
        record.take("WINDOW")
        if (k+1) % n == 0:
            record.endpoint(k+1, dt)
        grid = average(a["pd"], b["pd"])
        slab = slab_means(grid, speed*k*dt, speed*(k+1)*dt)
        cell = average(*[[gather(row, grid) for row in frame["w"]] for frame in (a, b)])
        rho = [(x[0]+y[0])/(2*V) for x, y in zip(a["gas"], b["gas"], strict=True)]
        weight = [faces[i, 0][0]*(rho[i]-rho[shift(i, 0, 1)]) for i in range(N)]
        shape = fsum(w*slab[i] for i, w in enumerate(weight))
        motion_work = fsum(w*(slab[i]-interp(cell, i, 0, rule)) for i, w in enumerate(weight))
        for value, key in ((shape, "shape"), (motion_work, "motion")):
            error = abs(value-expected[key])
            require(error <= TOLERANCE, f"{result['case']} step {k} {key}")
            errors.append(error)
    require(next(record.rows, None) is None, "trailing record")
    return max(errors)


def potential(n, m):
    """Positive faces and cell averages for n cells and m force nodes along x."""
    def phi(x):
        return -.25/pi*cos(tau*x)

    if m is None:
        return ([phi((i+1)/n) for i in range(n)],
                [-.25/pi*n/tau*(sin(tau*(i+1)/n)-sin(tau*i/n)) for i in range(n)])

    def cic(x):
        j = int(m*x)
        t = m*x-j
        return (1-t)*phi(j/m)+t*phi((j+1)/m)

    mean = []
    for i in range(n):
        low, high = i/n, (i+1)/n
        cuts = [low]+[j/m for j in range(1, m) if low < j/m < high]+[high]
        mean.append(n*fsum(.5*(cic(a)+cic(b))*(b-a) for a, b in zip(cuts, cuts[1:])))
    return [cic((i+1)/n) for i in range(n)], mean


def initial_rate(n, m, rule):
    # The particle source is always the exact same mode sampled at the
    # force nodes. This isolates quadrature from particle sampling noise.
    q = pi/n
    sinc = sin(q)/q
    rho = [1+.12*sinc*sin((2*i+1)*q) for i in range(n)]
    face, mean = potential(n, m)
    diff = []
    for i, value in enumerate(face):
        j = (i+1) % n
        center = (mean[i]+mean[j])/2
        if rule == "linear":
            center += (mean[i]+mean[j]-mean[i-1]-mean[(j+1) % n])/8
        diff.append(SPEED*(rho[i]-rho[j])*(value-center))
    rate = fsum(diff)
    if m is None or m == n:
        ratio = cos(q)*(sinc if m is None else cos(q))
        if rule == "linear":
            ratio *= 1+sin(q)**2
        exact = SPEED*.12*.25*sinc**2*(1-ratio)
        require(abs(rate-exact) <= TOLERANCE, "initial mode identity")
    return rate


def measure():
    doc = json.loads((DATA/"checks.json").read_bytes())
    packed = (DATA/"waves.json.gz").read_bytes()
    require(doc["source"] == SOURCE and sha(packed) == doc["archive"], "source and archive")
    waves = json.loads(gzip.decompress(packed))
    expected = {f"{m}-{f}-{n}" for m in MOTIONS for f in METHODS for n in LEVELS}
    require(expected == waves.keys() == doc["cases"].keys(), "complete wave set")
    errors = {key: compare_trace(raw, doc["cases"][key]) for key, raw in waves.items()}
    rows = [dict(gas=n, force=m or "continuum",
                 constant=initial_rate(n, m, "constant"), linear=initial_rate(n, m, "linear"))
            for n in SIZES for m in (*SIZES, None)]
    return dict(archive=doc["archive"], max_step_error=max(errors.values()), initial_rate=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare against the archived matrix")
    result = measure()
    if parser.parse_args().check:
        reference = json.loads((DATA/"sweep.json").read_bytes())
        require(result["archive"] == reference["archive"], "matrix archive")
        for a, b in zip(result["initial_rate"], reference["initial_rate"], strict=True):
            require((a["gas"], a["force"]) == (b["gas"], b["force"]), "grid")
            for rule in ("constant", "linear"):
                require(isclose(a[rule], b[rule], rel_tol=TOLERANCE, abs_tol=1e-16), rule)
        require(0 <= reference["max_step_error"] <= TOLERANCE, "published step check")
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
