"""Integrate measured work and the low-mode vacuum stress of archived layers."""

import gzip
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
CUTS = (20, 10, 5)


def stress(width, projection):
    """Call projection(kx,ky,s) for the two complex surface amplitudes."""
    scale = math.tau/width
    cap = width//min(CUTS)
    terms = []
    for n in range(1, cap+1):
        for m in range(-cap, cap+1):
            if not m or n*n+m*m > cap**2:
                continue
            kx, ky, s = n*scale, m*scale, math.hypot(n, m)*scale
            top, bottom = projection(kx, ky, s)
            t = kx*ky*(abs(top)**2+abs(bottom)**2)/s**3
            if not math.isfinite(t):
                raise ValueError("invalid projection")
            terms.append((n*n+m*m, t))
    return {str(c): math.fsum(t for a, t in terms if a*c*c <= width**2) for c in CUTS}


def picture(path, width, record):
    import numpy as np

    raw = path.read_bytes()
    count, t = struct.unpack_from("<Qd", raw)
    if (hashlib.sha256(raw).hexdigest() != record["sha256"]
            or count != record["count"] or t != record["time"] or (1.5*t) % 1):
        raise ValueError("wrong archive or non-integer shear")
    q = np.frombuffer(raw, "<f4", offset=16).reshape(count, 10).T.copy(order="C").astype(float)
    x, y, z, gas, rho, *_, dust_density = q
    mass = gas*(1+dust_density/rho)
    if abs(mass.sum()/(record["gas"]["mass"]+record["dust"]["mass"])-1) > 1e-12:
        raise ValueError("mass mismatch")

    def projection(kx, ky, s):
        phase = kx*x+ky*y
        c, d = mass*np.cos(phase), -mass*np.sin(phase)

        def amplitude(depth):
            w = np.exp(-s*depth)
            return complex((w*c).sum(), (w*d).sum())/width**2

        return amplitude(6-z), amplitude(z)

    return dict(time=t, sha256=record["sha256"], stress=stress(width, projection))


def quadrature(values, dt):
    n = len(values)-1
    if n < 2 or n % 2:
        raise ValueError("need a positive even interval count")
    odd = math.fsum(values[1::2])
    even = math.fsum(values[2:-1:2])
    return dict(left=dt*(values[0]+odd+even), right=dt*(odd+even+values[-1]),
                simpson=dt*(values[0]+4*odd+2*even+values[-1])/3)


def trapezoid(values, dt):
    return dt*((values[0]+values[-1])/2+math.fsum(values[1:-1]))


def sensitivity(rows):
    from vertical import energy

    budget = energy(rows)
    lost = budget["cooled"]
    terms = {}
    for key in ("energy", "owed", "added"):
        terms[key] = (rows[-1][key]-rows[0][key])/lost
    work = []
    for key in ("gravity", "reynolds"):
        values = [1.5*r[key]/lost for r in rows]
        terms[key] = trapezoid(values, 0.1)
        work.append(values)
    total = [a+b for a, b in zip(*work)]
    integrals = quadrature(total, 0.1)
    for i in (1, 2, 5, 10, 20):
        if (len(rows)-1) % i:
            raise ValueError("inexact stride")
        integrals[f"trap_{i/10}"] = trapezoid(total[::i], i/10)
    r = 1+terms["energy"]+terms["owed"]-terms["added"]
    residual = {key: r-val for key, val in integrals.items()}
    if abs(residual["trap_0.1"]-budget["residual"]) > 1e-12:
        raise ValueError("budget mismatch")
    return dict(terms=terms, residual=residual, cooled=lost)


def window(history, frames, first, last):
    rows = history[first*10:last*10+1]
    result = sensitivity(rows)
    if first >= 50:
        points = [p for p in frames if first <= p["time"] <= last]
        if [p["time"] for p in points] != list(range(first, last+1, 2)):
            raise ValueError("incomplete frame sequence")
        work = {str(c): 1.5*trapezoid([p["stress"][str(c)] for p in points], 2)/result["cooled"]
                for c in CUTS}
        result.update(exterior=work, remainder={k: result["residual"]["trap_0.1"]-v for k, v in work.items()})
    return result


def reduce(frames):
    from vertical import read_history

    records = json.loads(gzip.decompress((HERE/"pictures.json.gz").read_bytes()))
    result = {}
    for label in ("D", "W"):
        h = read_history(label)
        if ([r["sha256"] for r in records[label]] != [r["sha256"] for r in frames[label]]
                or [p["time"] for p in frames[label]] != list(range(50, 101, 2))):
            raise ValueError("wrong selection")
        windows = [(20, 100), (50, 100)]+[(i, i+10) for i in range(50, 100, 10)]
        result[label] = {f"{a}-{b}": window(h, frames[label], a, b) for a, b in windows}
    result["difference"] = {
        span: {key: {k: v-result["D"][span][key][k] for k, v in values.items()}
               for key, values in report.items() if isinstance(values, dict)}
        for span, report in result["W"].items()}
    return result


if __name__ == "__main__":
    if len(sys.argv) > 1:
        records = json.loads(gzip.decompress((HERE/"pictures.json.gz").read_bytes()))
        data = {n: [picture(Path(sys.argv[1])/n/f"snap-{i:04d}.bin", width, r)
                    for i, r in enumerate(records[n], 25)] for n, width in [("D", 20), ("W", 40)]}
    else:
        data = reduce(json.loads((HERE/"modes.json").read_bytes()))
    print(json.dumps(data, sort_keys=True, indent=2, allow_nan=False))
