"""Decode accepted gas and magnetic vectors and audit opening face selections."""
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
import struct
import sys

sys.path.append(str(Path(__file__).resolve().parent.parent/"pressure-contrast"))
from census import flags, neighbors, overlap, require

TICKS = (0, 11, 12, 13, 32, 48, 64)
RULES = ("drift", "local", "pressure", "interface")


def sphere(n, i):
    """Enumerate all points within two edges directly in cubic coordinates."""
    z, rem = divmod(i, n*n)
    y, x = divmod(rem, n)
    for k in range(-2, 3):
        for j in range(abs(k)-2, 3-abs(k)):
            r = 2-abs(j)-abs(k)
            base = (((z+k) % (2*n))*n+(y+j) % n)*n
            for h in range(-r, r+1):
                yield base+(x+h) % n


def interface(n, vectors):
    require(len(vectors) == 2*n**3, "missing cell")
    power = [x*x+y*y+z*z for x, y, z in vectors]
    require(all(math.isfinite(p) for p in power), "nonfinite pressure")
    marked = bytearray(len(power))
    peak = [max(power[k] for k in sphere(n, i)) for i in range(len(power))]
    for i, p in enumerate(power):
        for j, _ in neighbors(n, i):
            q = power[j]
            if 2*min(p, q) < max(p, q) and 2*max(p, q) >= max(peak[i], peak[j]):
                marked[i] = marked[j] = 1
    return marked


def mask(n, step, rule, vectors):
    marked = (flags if rule == "pressure" else interface)(n, vectors)
    scaled = [math.hypot(*v)**2/1e-6 for v, m in zip(vectors, marked) if m]
    return dict(marked=sum(marked), marks=sha256(marked).hexdigest(),
                median=statistics.median(scaled) if scaled else None,
                **overlap(n, marked, step//(n//16)))


def clocks(n, mode):
    require(n in (16, 32) and mode in ("short", "track"), "unknown grid or mode")
    m = n//16
    if mode == "track":
        return [i*m for i in TICKS]
    return [0, *range(11*m, 13*m+1)]


def unpack(raw, n, mode):
    header = f"PAIRED_TUBE_1 {n}\n".encode()
    width = 8+208*2*n**3
    steps = clocks(n, mode)
    require(raw.startswith(header) and len(raw) == len(header)+len(steps)*width, "frame layout")
    for idx, step in enumerate(steps):
        offset = len(header)+idx*width
        buf = raw[offset:offset+width]
        require(buf[:8] == struct.pack("<Q", step), "clock")
        yield step, buf


def decode(raw, n, rule, mode):
    require(rule in RULES, "rule")
    rows = []
    count = 2*n**3
    for step, buf in unpack(raw, n, mode):
        cells = list(struct.iter_unpack("<26d", buf[8:]))
        require(all(all(map(math.isfinite, v)) and v[0] > 0 and v[5] > 0 and v[6:16] == v[16:]
                    for v in cells), "invalid gas or duplicated state")
        coupled, gas, field = sha256(), sha256(), sha256()
        for row, b in struct.iter_unpack("<128s32x24s24x", buf[8:]):
            coupled.update(row)
            field.update(b)
            gas.update(row[:40])
        vectors = [v[10:13] for v in cells]
        totals = [math.fsum(v[k] for v in cells) for k in range(5)]
        power = math.fsum(math.hypot(*b)**2 for b in vectors)/count
        if not step:
            seed = vectors
            b2 = power
            initial = totals
            require(all(v[:4] == (n**-3,)*3+(2*n**-3,) and abs(v[5]-1) <= 1e-12
                        for v in cells), "initial material")
            scales = [initial[0]] + [math.sqrt(2*initial[0]*initial[4])]*3 + [initial[4]]
        drift = [(x-y)/s for x, y, s in zip(totals, initial, scales)]
        pressure = max(abs((5/3-1)*((v[4]-0.5*sum(x*x for x in v[1:4])/v[0])*n**3
                                    -0.5*sum(x*x for x in v[10:13]))-v[5]) for v in cells)
        mean = math.hypot(*(math.fsum(x)/count for x in zip(*vectors)))/.001
        require(max(map(abs, drift)) <= 1e-10 and pressure <= 1e-12 and mean <= 1e-9,
                "saved budgets or closure")
        axial = math.fsum(abs(2*z-x)/math.sqrt(5) for x, _, z in vectors)/count/math.sqrt(b2)
        rms = [math.sqrt(math.fsum(c[j]**2 for c in cells)/count) for j in (13, 14, 15)]
        row = dict(step=step, frame=sha256(buf).hexdigest(), coupled=coupled.hexdigest(),
                   gas=gas.hexdigest(), field=field.hexdigest(), energy=power/b2, axial=axial,
                   divergence_rms=rms, mean=mean, budget=drift, pressure_error=pressure)
        if rule in ("pressure", "interface") and step != clocks(n, mode)[-1] and (
                mode == "track" or step):
            row["mask"] = mask(n, step, rule, vectors)
        if step == 4*n:
            shift = n//16
            def offset(i):
                z, rem = divmod(i, n*n)
                y, x = divmod(rem, n)
                return (((z+2*shift) % (2*n))*n+(y+shift) % n)*n+(x+shift) % n
            row["translated"] = math.fsum(math.dist(v, vectors[offset(i)])
                                          for i, v in enumerate(seed))/count/.001
        rows.append(row)
    return dict(n=n, rule=rule, mode=mode, b2=b2, rows=rows)


if __name__ == "__main__":
    mode, n, rule = sys.argv[1:]
    source = "coupled.bin" if mode == "short" else "history.bin"
    print("SCAN", json.dumps(decode(Path(source).read_bytes(), int(n), rule, mode),
                             sort_keys=True, allow_nan=False))
