"""Separate exact applied kick work and changes in gas and particle potential."""
import argparse
import gzip
import json
import math
from math import fsum
from pathlib import Path
import subprocess
import sys

from spectral import deposit, diagonal, gather, points, solve

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from verify import DATA, H, LEVELS, METHODS, REFERENCE, delta, dot, near, numbers, replay, require, sha

SOURCE = "69a4a3925564cc01b810200a8ea0dfe26169856a"
OLD = REFERENCE / "m4_volume_cic/4fe11a1392/traces.json.gz"


def catalogue(method, n):
    require(method in METHODS and n in LEVELS, "method and clock")
    checks = (DATA/"checks.json").read_bytes()
    require(sha(checks) == "a1f2b6d58905efb3f7d25c3c2c20cf59357af486a8b6c480ef31f04668b60f51",
            "live source")
    seal = json.loads(checks)["jobs"][str(n)]["runs"][method]
    raw = (DATA/f"{method}-{n}.txt.gz").read_bytes()
    require(sha(raw) == seal["sha256"], "compressed trace")
    raw = gzip.decompress(raw)
    require(sha(raw) == seal["raw"], "live trace")
    text = raw.decode("ascii")
    parent = replay(text, method, n)
    lines = text.split("RESUME\n")[0].splitlines()
    samples, work = [], []
    for i, line in enumerate(lines):
        if line.startswith("WINDOW "):
            work.append(float(line.split()[6]))
        if line.startswith("SAMPLE "):
            _, step, call, time, pair, total = line.split()
            epoch = (int(step)+int(call))*(4//n)
            require(float(time) == epoch*H/4, "physical epoch")
            dm = [numbers(s.split()[2:], 13) for s in lines[i+1:i+65]]
            gas = [numbers(s.split()[2:], 10) for s in lines[i+65:i+92]]
            samples.append(dict(epoch=epoch, dm=dm, gas=gas, pair=float(pair), total=float(total)))
    require(len(samples) == 4*n and len(work) == 2*n, "kick census")
    return parent, samples, work


def inputs(samples):
    for frame in samples:
        yield " ".join(map(str, [frame["epoch"]] + [a[0] for a in frame["gas"]] +
                          [x for a in frame["dm"] for x in a[:4]]))+"\n"


def weights(tokens):
    require(len(tokens) > 0 and len(tokens) % 2 == 0, "CIC support")
    row = {int(i): float(w) for i, w in zip(tokens[::2], tokens[1::2])}
    require(len(row)*2 == len(tokens) and all(0 <= i < 512 and 0 <= w <= 1 for i, w in row.items()),
            "invalid CIC data")
    near([fsum(row.values())], [1.], "CIC normalization")
    return row


def prior_rows():
    raw = OLD.read_bytes()
    require(sha(raw) == "e636a67111a1306eec7fda0be994740a0c6536b60343697abf4330f85851caa6",
            "prior contact hash")
    old = json.loads(gzip.decompress(raw))["slurm"]["volume"]
    frames = {}
    for line in old.splitlines():
        if line.startswith("FRAME "):
            epoch = int(4*float(line.split()[2])/H)
            frames[epoch] = []
        if line.startswith("ROW "):
            frames[epoch].append(weights(line.split()[1:]))
    require(set(frames) == {0, 4, 8} and all(len(v) == 27 for v in frames.values()), "prior rows")
    return frames


def parse(lines, epoch, prior):
    header = next(lines).split()
    require(header[:2] == ["ENERGY", str(epoch)], "source epoch")
    energy = numbers(header[2:], 3)
    gas, dm, rows = [], [], []
    for i in range(27):
        values = next(lines).split()
        require(values[:2] == ["CELL", str(i)], "cell order")
        gas.append(numbers(values[2:9], 7))
        row = weights(values[9:])
        if epoch in prior:
            ref = prior[epoch][i]
            require(max(abs(row.get(k, 0.)-ref.get(k, 0.)) for k in row.keys() | ref.keys()) <= 1e-10,
                    "historical assignment")
        rows.append(row)
    for i in range(64):
        values = next(lines).split()
        require(values[:2] == ["DM", str(i)], "particle order")
        dm.append(numbers(values[2:], 6))
    return dict(energy=energy, gas=gas, dm=dm, rows=rows)


class Audit:
    def __init__(self):
        self.errors = {}

    def check(self, key, values):
        error = max(map(abs, values))
        require(math.isfinite(error) and error <= 1e-10, key)
        self.errors[key] = max(error, self.errors.get(key, 0.))

    def solve(self, frame, q, method):
        gas, dm, rows = frame["gas"], frame["dm"], q["rows"]
        p = [points(x[1:4]) for x in dm]
        mg, md = [a[0] for a in gas], [a[0] for a in dm]
        g, d = deposit(rows, mg), deposit(p, md)
        phi_g, ag = solve(g)
        phi_d, ad = solve(d)
        energy = [.5*dot(g, phi_g), dot(g, phi_d), .5*dot(d, phi_d)-diagonal(p, md)]
        self.check("cross symmetry", [energy[1]-dot(d, phi_g)])
        self.check("potential terms", delta(q["energy"], energy))
        self.check("live potential", [energy[0]+energy[1]+frame["pair"]-frame["total"]])
        self.check("volume", [a[0]-b[8] for a, b in zip(q["gas"], gas)])
        fields = [a[1:] for a in q["gas"]]+q["dm"]
        self.check("source acceleration", [v-gather(row, axis)
                   for data, row in zip(fields, rows+p) for v, axis in zip(data, ag+ad)])
        self.check("gas acceleration", [a[k+1]+a[k+4]-b[5+k]
                   for a, b in zip(q["gas"], gas) for k in range(3)])
        self.check("particle acceleration", [a[k]+b[k+10]-b[k+7]
                   for a, b in zip(q["dm"], dm) for k in range(3)])
        if method == "cic":
            self.check("CIC control", [energy[2]-frame["pair"]] +
                       [v for a, b in zip(q["dm"], dm) for v in delta(a[3:], b[10:])])
        for k in range(3):
            self.check("net force", [
                fsum(m*a[1+k] for m, a in zip(mg, q["gas"])),
                fsum(m*a[3+k] for m, a in zip(md, q["dm"])),
                fsum(m*a[4+k] for m, a in zip(mg, q["gas"])) +
                fsum(m*a[k] for m, a in zip(md, q["dm"]))])
        return g, d, phi_g, phi_d


def average(a, b):
    return [.5*(x+y) for x, y in zip(a, b)]


def kicks(frame, q, h):
    # All source contributions see the velocity at the midpoint of the
    # actual combined kick. Half the separate velocity increment would
    # miss the cross term of the kinetic energy.
    rates = [0.]*4
    for g, a in zip(frame["gas"], q["gas"]):
        mean = [g[1+k]/g[0]+h*g[5+k]/4 for k in range(3)]
        rates[0] += g[0]*dot(mean, a[1:4])
        rates[1] += g[0]*dot(mean, a[4:])
    for d, a in zip(frame["dm"], q["dm"]):
        mean = [d[4+k]+h*d[7+k]/4 for k in range(3)]
        rates[2] += d[0]*dot(mean, a[:3])
        rates[3] += d[0]*dot(mean, d[10:])
    return [h*r/2 for r in rates]


def analyze(text, method, n):
    parent, samples, work = catalogue(method, n)
    lines = iter(text.splitlines())
    prior = prior_rows()
    audit = Audit()
    terms = []
    previous = None
    for i, booked in enumerate(work):
        a, b = samples[2*i:2*i+2]
        qa = parse(lines, a["epoch"], prior)
        qb = parse(lines, b["epoch"], prior)
        require(previous is None or previous == qa, "inter-kick source continuity")
        previous = qb
        g0, d0, pg0, pd0 = audit.solve(a, qa, method)
        g1, d1, pg1, pd1 = audit.solve(b, qb, method)
        w = [x+y for x, y in zip(kicks(a, qa, H/n), kicks(b, qb, H/n))]
        audit.check("applied work", [fsum(w)-booked])
        # Exact midpoint product, cell by cell. Each term is a change
        # of nodal mass. Integrating a potential against either has
        # units of energy.
        mass, shape = [0.]*512, [0.]*512
        for ca, cb, wa, wb in zip(a["gas"], b["gas"], qa["rows"], qb["rows"]):
            for j in wa.keys() | wb.keys():
                u, v = wa.get(j, 0.), wb.get(j, 0.)
                mass[j] += (cb[0]-ca[0])*.5*(u+v)
                shape[j] += .5*(ca[0]+cb[0])*(v-u)
        audit.check("gas deposit", [u+v-d for u, v, d in zip(mass, shape, delta(g1, g0))])
        pg, pd = average(pg0, pg1), average(pd0, pd1)
        mm, ms = dot(mass, pg), dot(shape, pg)
        cm, cs, cp = dot(mass, pd), dot(shape, pd), dot(delta(d1, d0), pg)
        u = b["pair"]-a["pair"]
        audit.check("product rule", [mm+ms-(qb["energy"][0]-qa["energy"][0]),
                    cm+cs+cp-(qb["energy"][1]-qa["energy"][1])])
        gg, gd, dg, dd = w[0]+mm+ms, w[1]+cm+cs, w[2]+cp, w[3]+u
        total = booked+b["total"]-a["total"]
        audit.check("energy closure", [gg+gd+dg+dd-total])
        terms.append(dict(gg_work=w[0], gd_work=w[1], dg_work=w[2], dd_work=w[3],
                          gg_mass=mm, gg_shape=ms, gd_mass=cm, gd_shape=cs, dg_position=cp,
                          dd_potential=u, gg=gg, gd=gd, dg=dg, dd=dd, cross=gd+dg,
                          timing=dd-parent["defects"][i], total=total))
    require(next(lines, None) is None, "trailing source output")
    sums = {key: fsum(t[key] for t in terms) for key in terms[0]}
    audit.check("parent budget", [sums["total"]-parent["energy"]])
    return dict(intervals=terms, sums=sums, errors=audit.errors)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    parser.add_argument("method", choices=METHODS)
    parser.add_argument("level", type=int, choices=LEVELS)
    parser.add_argument("out", type=Path)
    parser.add_argument("--threads", type=int, default=1)
    args = parser.parse_args()
    _, samples, _ = catalogue(args.method, args.level)
    stdout = subprocess.run([args.executable.resolve(), str(args.threads)],
                            input="".join(inputs(samples)).encode("ascii"),
                            stdout=subprocess.PIPE, check=True).stdout
    summary = analyze(stdout.decode("ascii"), args.method, args.level)
    summary.update(source=SOURCE, binary=sha(args.executable.read_bytes()), trace=sha(stdout),
                   method=args.method, level=args.level)
    args.out.with_suffix(".txt").write_bytes(stdout)
    args.out.with_suffix(".json").write_text(json.dumps(summary, allow_nan=False, sort_keys=True)+"\n")


if __name__ == "__main__":
    main()
