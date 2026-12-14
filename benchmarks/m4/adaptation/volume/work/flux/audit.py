"""Replay both force directions, transport, restart and gas work independently."""
import argparse
import json
from math import cos, fsum, isfinite, log, pi, sin, tau
from pathlib import Path
import re
import sys

from modes import AXES, DX, GAMMA, N, V, gather, interp, shift, solve, xyz

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"force/live"))
from verify import H, TOL, apply, delta, dot, numbers, require, rms, sha, totals

METHODS = ("spectral", "constant", "linear")
MOTIONS = ("fixed", "drift")
LEVELS = (1, 2)
SOURCE = "90b15e9ce7bdc9d6a082b684c65207e043595f8c"
DATA = HERE.parents[5]/"tests/reference/m4_face_work"/SOURCE[:10]


def entropy(gas):
    return fsum(x[0]*(log(x[9])-GAMMA*log(x[0]/x[8])) for x in gas)/fsum(x[0] for x in gas)


def average(x, y):
    return [(v+w)*.5 for v, w in zip(x, y, strict=True)]


class Audit:
    def __init__(self):
        self.errors = {}

    def check(self, name, differences):
        errors = list(map(abs, differences))
        require(errors and all(isfinite(x) and x <= TOL for x in errors), name)
        self.errors[name] = max(max(errors), self.errors.get(name, 0.))

    def initial(self, frame):
        gas, dm, a = frame["gas"], frame["dm"], frame["a"]
        sinc = sin(pi/4)/(pi/4)
        analytic_gas, analytic_dm = [], []
        for i, (g, p) in enumerate(zip(gas, dm, strict=True)):
            x = tau*DX*xyz(i)[0]
            y = x+pi/4
            rho = 1+.12*sinc*sin(y)
            u = .125-.06*sinc*sin(y)
            e = 1/(GAMMA-1)+.5*rho*u*u+.5*.25**2
            self.check("initial gas", delta(g[:5], [rho*V, rho*V*u, 0., 0., e*V])+[g[9]-1.])
            self.check("initial particles", delta(p[:7], [(1+.25*cos(x))/64] +
                                                 [q*DX for q in xyz(i)]+[0.]*3))
            analytic_gas.append([-.5*sinc*sin(y), 0., 0.])
            analytic_dm.append([.24*cos(x), 0., 0.])

        def error(values, target):
            return rms([delta(x, y) for x, y in zip(values, target, strict=True)])/rms(target)
        return dict(gas=error(a["gd"], analytic_gas), particles=error(a["dg"], analytic_dm))

    def sample(self, gas, dm, method, displacement, pair, potential):
        require(all(g[0] > 0 and g[8] > 0 and g[9] > 0 for g in gas), "thermodynamics")
        require(all(p[0] > 0 and all(0 <= x < 1 for x in p[1:4]) for p in dm), "particle data")
        self.check("volume", [g[8]-V for g in gas])
        frame = solve(gas, dm, displacement, method)
        a = frame["a"]
        self.check("potential energy", [frame["u"]["dd"]-pair, fsum(frame["u"].values())-potential])
        for rows, field, own, cross in ((gas, 5, "gg", "gd"), (dm, 7, "dd", "dg")):
            self.check("gas acceleration" if own == "gg" else "particle acceleration",
                       [x[field+k]-a[own][i][k]-a[cross][i][k] for i, x in enumerate(rows) for k in AXES])
        self.check("pair acceleration", [p[10+k]-a["dd"][i][k] for i, p in enumerate(dm) for k in AXES])
        def net(tag, rows, k):
            return fsum(x[0]*v[k] for x, v in zip(rows, a[tag], strict=True))

        for k in AXES:
            self.check("reciprocal force", [net("gg", gas, k), net("dd", dm, k),
                                            net("gd", gas, k)+net("dg", dm, k)])
            self.check("measured momentum", [fsum(x[0]*x[5+k] for x in gas)+fsum(x[0]*x[7+k] for x in dm)])
        if method != "spectral":
            phi = [gather(row, frame["pd"]) for row in frame["w"]]
            for k in AXES:
                density = [row[k+1]/V for row in gas]
                transferred = fsum(interp(density, i, k, method)*(phi[shift(i, k, 1)]-phi[i])*DX**2
                                   for i in range(N))
                self.check("sample adjoint", [transferred+fsum(row[k+1]*v[k]
                                                for row, v in zip(gas, a["gd"], strict=True))])
        return frame

    def heat(self, gas, field):
        for row, b in zip(gas, field, strict=True):
            kinetic = .5*dot(row[1:4], row[1:4])/row[0]
            self.check("gas pressure", [(row[4]-kinetic)/row[8]-.5*dot(b, b)-row[9]/(GAMMA-1)])
            self.check("longitudinal field", delta(b, [.25, 0., 0.]))

    def transport(self, a, b, dt, field, faces):
        opened, drifting, w0 = apply(a["gas"], a["dm"], dt)
        closed, final, w1 = apply(b["gas"], b["dm"], dt)
        for f, target in zip(drifting, b["dm"], strict=True):
            self.check("particle drift", [target[0]-f[0]]+delta(f[4:7], target[4:7])+
                       delta([x+dt*y for x, y in zip(f[1:4], f[4:7])], target[1:4], True))
        moved = [row[:5] for row in opened]
        volumes = [g[8] for g in opened]
        for (i, k), (sweep, flux) in faces.items():
            j = shift(i, k, 1)
            volumes[i] += sweep
            volumes[j] -= sweep
            for axis, value in enumerate(flux):
                moved[i][axis] -= value
                moved[j][axis] += value
        self.check("swept volume", delta(volumes, [g[8] for g in b["gas"]]))
        self.check("gas integrals", [x-y for m, g in zip(moved, b["gas"]) for x, y in zip(m, g[:5])])
        for states, offset in ((a["gas"], 0), (opened, 0), (b["gas"], 3), (closed, 3)):
            self.heat(states, [f[offset:offset+3] for f in field])
        return closed, final, w0+w1

    def work(self, a, b, dt, method, faces, applied, closed):
        work = {tag: 0. for tag in a["a"]}
        central = []
        # The momentum in a kinetic kick is its half-kick midpoint.
        for frame in (a, b):
            for name, acc, offset, tags in (("gas", 5, 1, ("gg", "gd")), ("dm", 7, 4, ("dd", "dg"))):
                state = frame[name]
                p = [[row[k+offset]*(1. if name == "gas" else row[0])+row[0]*row[k+acc]*dt/4
                      for k in AXES] for row in state]
                for tag in tags:
                    work[tag] += dt/2*fsum(dot(x, y) for x, y in zip(p, frame["a"][tag], strict=True))
                if name == "gas":
                    central.append([[row[k]/V for row in p] for k in AXES])
        self.check("kick work", [fsum(work.values())-applied])
        # Each component sees the same average of endpoint potentials.
        # Only the particle potential has a new cross-force comparator.
        mean = average(a["pd"], b["pd"])
        psi = [[gather(row, mean) for row in frame["w"]] for frame in (a, b)]
        phi = [[gather(row, frame["pd"]) for row in frame["w"]] for frame in (a, b)]
        bar = average(*psi)
        rho = [(x[0]+y[0])/(2*V) for x, y in zip(a["gas"], b["gas"])]
        shape = fsum(r*V*(y-x) for r, x, y in zip(rho, *psi))
        mass, lab, matched, moving = [], [], [], []
        # The spectral solve uses the same constant face probe as the
        # constant variant. Only the adjoint variants must cancel it.
        for (i, k), (sweep, flux) in faces.items():
            j = shift(i, k, 1)
            jump = bar[j]-bar[i]
            mass.append(flux[0]*jump)
            moving.append(-sweep*interp(rho, i, k, method)*jump)
            for u, field in zip(central, phi):
                flow = dt/2*DX**2*interp(u[k], i, k, method)
                lab.append(flow*jump)
                matched.append(flow*(field[j]-field[i]))
        dm = fsum(mass)
        gd = work["gd"]+dm+shape
        common = average(a["pg"], b["pg"])
        dg = work["dg"]+fsum(x[0]*(gather(new, common)-gather(old, common))
                             for x, old, new in zip(a["dm"], a["p"], b["p"]))
        self.check("cross potential", [gd+dg-work["gd"]-work["dg"]-b["u"]["gd"]+a["u"]["gd"]])
        terms = dict(force=work["gd"]+fsum(matched),
                     temporal=fsum(lab)-fsum(matched),
                     motion=fsum(moving)+shape,
                     flux=dm-fsum(lab)-fsum(moving))
        if method != "spectral":
            self.check("momentum adjoint", [terms["force"]])
        self.check("gas transport", [fsum(terms.values())-gd])
        total = applied+fsum(b["u"].values())-fsum(a["u"].values())
        gg = work["gg"]+b["u"]["gg"]-a["u"]["gg"]
        dd = work["dd"]+b["u"]["dd"]-a["u"]["dd"]
        self.check("energy budget", [gg+gd+dg+dd-total])
        return dict(total=total, gg=gg, gd=gd, dg=dg, dd=dd, **terms,
                    kick=work["gd"], shape=shape, mass=dm, entropy=entropy(closed)-entropy(a["gas"]))


class Trace:
    def __init__(self, text, n):
        lines = text.splitlines()
        require(text.endswith("\n") and lines.count("RESUME") == 1, "joint restart")
        idx = lines.index("RESUME")
        start = next(i for i, x in enumerate(lines) if x.startswith(f"SAMPLE {n} 0 "))
        stop = next(i for i, x in enumerate(lines) if x.startswith(f"ENDPOINT {2*n} "))
        require(lines[start:stop] == lines[idx+1:-1], "restarted trajectory")
        require(re.fullmatch("MATCH [0-9a-f]{64}", lines[-1]), "native restart match")
        self.digest = lines[-1].split()[1]
        self.rows = iter(lines[:idx])

    def take(self, name):
        row = next(self.rows, "").split()
        require(row and row[0] == name, "expected "+name)
        return row[1:]

    def block(self, name, size):
        out = []
        for i in range(N):
            row = self.take(name)
            require(row[0] == str(i), "permanent order")
            out.append(numbers(row[1:], size))
        return out

    def endpoint(self, i, dt):
        t, stamp, *rest = numbers(self.take("ENDPOINT"), 10)
        require(t == i and stamp == i*dt and min(rest[5:]) >= 0, "endpoint")
        return rest[:5], self.block("STATE", 6), rest[5:]

    def sample(self, audit, i, call, dt, speed, method):
        t, c, stamp, pair, potential = numbers(self.take("SAMPLE"), 5)
        require((t, c, stamp) == (i, call, (i+call)*dt), "force clock")
        dm, gas = self.block("PART", 13), self.block("GAS", 10)
        return audit.sample(gas, dm, method, speed*stamp, pair, potential)

    def transfer(self, audit, index, dt, speed):
        i, count, mixed, gcl = numbers(self.take("SMOOTH"), 4)
        # With bins 0 and 1, each of two fine intervals has one midpoint
        # and one closing tick. Each of N mixed x faces commits twice.
        require((i, count, mixed) == (index, 4, 2*N) and 0 <= gcl <= TOL, "two gas clocks")
        i, event, width, posts, err = numbers(self.take("TRANSFERS"), 5)
        require((i, event, width, err) == (index, 0, 3*N, 0.), "smooth contacts")
        field = self.block("MAGNETIC", 6)
        faces = {}
        # The lo-to-hi key may point along the negative coordinate axis.
        for _ in range(3*N):
            row = self.take("FLOW")
            l, r, *image = map(int, row[:5])
            require(0 <= l < r < N, "face order")
            direction = [y+4*w-x for x, y, w in zip(xyz(l), xyz(r), image)]
            require(sum(map(abs, direction)) == 1, "periodic image")
            k = next(k for k in AXES if direction[k])
            sign = direction[k]
            i = l if sign == 1 else r
            expected = 1 if l % 2 == 0 and r % 2 == 0 else 2
            require(list(map(int, row[5:10])) == [expected, 1, 1, 0, 0], "face history")
            posts -= expected
            sweep, *flux = numbers(row[10:], 6)
            audit.check("rigid sweep", [sign*sweep-(speed*DX**2*dt if k == 0 else 0.)])
            require((i, k) not in faces, "duplicate face")
            faces[i, k] = sign*sweep, [sign*x for x in flux]
        require(posts == 0, "face count")
        return field, faces


def measure(text, case, n):
    motion, method = case.split("-")
    require(motion in MOTIONS and method in METHODS and n in LEVELS, "unregistered wave")
    speed = .125 if motion == "drift" else 0.
    dt = H/n
    audit = Audit()
    trace = Trace(text, n)
    header = trace.take("WAVE")
    require(header[:2] == [case, str(n)] and numbers(header[2:], 1) == [dt], "case or step")
    start, particles, div = trace.endpoint(0, dt)
    audit.check("constant field divergence", div)
    frames = [div]
    intervals = []
    previous = None
    for i in range(2*n):
        a = trace.sample(audit, i, 0, dt, speed, method)
        b = trace.sample(audit, i, 1, dt, speed, method)
        if i == 0:
            initial = audit.initial(a)
            initial_energy = start[4]+fsum(a["u"].values())
            initial_entropy = entropy(a["gas"])
            audit.check("initial totals", delta(start, totals(a["gas"], a["dm"])))
            audit.check("initial positions", [x-y for p, q in zip(particles, a["dm"])
                                              for x, y in zip(p, q[1:7])])
        else:
            for tag, state in zip(("gas", "dm"), previous, strict=True):
                audit.check(tag+" continuity", [x-y for p, q in zip(a[tag], state) for x, y in zip(p, q)])
        field, faces = trace.transfer(audit, i, dt, speed)
        closed, final, applied = audit.transport(a, b, dt, field, faces)
        previous = closed, final
        terms = audit.work(a, b, dt, method, faces, applied, closed)
        intervals.append(terms)
        row = trace.take("WINDOW")
        index, calls, reviews, *stats = numbers(row[:6], 6)
        require((index, calls, reviews) == (i, 2, 0), "window order")
        peaks = [max(abs(v) for x in frame["gas"] for v in x[5:8]) for frame in (a, b)]
        audit.check("force and work", delta(stats, peaks+[applied]))
        residual = numbers(json.loads(" ".join(row[6:])), 5)
        before, after = totals(a["gas"], a["dm"]), totals(closed, final)
        change = delta(after, before)
        change[4] -= applied
        audit.check("conservation", change+residual+delta(residual, change))
        if (i+1) % n == 0:
            end, particles, div = trace.endpoint(i+1, dt)
            audit.check("endpoint", delta(end, after)+[x-y for p, q in zip(particles, final)
                                                       for x, y in zip(p, q[1:7])])
            audit.check("constant field divergence", div)
            frames.append(div)
    require(next(trace.rows, None) is None, "trailing records")
    sums = {k: fsum(row[k] for row in intervals) for k in intervals[0]}
    audit.check("full energy", [end[4]+fsum(b["u"].values())-initial_energy-sums["total"]])
    audit.check("full entropy", [entropy(closed)-initial_entropy-sums["entropy"]])
    return dict(case=case, level=n, trace=sha(text.encode()), digest=trace.digest, initial=initial,
                divergence=frames, intervals=intervals, totals=sums, errors=audit.errors,
                entropy_decreases=sum(row["entropy"] < -TOL for row in intervals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case")
    parser.add_argument("level", type=int, choices=LEVELS)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    result = measure(args.trace.read_text(encoding="ascii"), args.case, args.level)
    print(json.dumps(result, sort_keys=True, allow_nan=False))
