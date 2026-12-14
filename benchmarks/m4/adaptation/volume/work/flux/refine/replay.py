"""Recover the KDK work, asynchronous face transport and periodic energy from a trace."""
import hashlib
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np

from mesh import coordinate, interpolate, plane, require, slab_work, solve

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from audit import H, LEVELS, METHODS, MOTIONS, TOL, Trace, numbers, sha

SOURCE = "a24a57ec4ea116a5ae59a3ec57b35ed31fcd1ca8"
DATA = HERE.parents[6]/"tests/reference/m4_face_work"/SOURCE[:10]
GRIDS = {f"g{n}p{m}": (n, m) for n, m in product((4, 8), (8, 16))}
FIRST = tuple("-".join(key) for key in product(MOTIONS, METHODS, GRIDS))
CASES = tuple(key+"-sub2" for key in FIRST)


def mean_entropy(gas):
    s = np.log(gas[:, 9])-(5/3)*np.log(gas[:, 0]/gas[:, 8])
    return np.average(s, weights=gas[:, 0])


def total(gas, dm):
    m, v = dm[:, 0], dm[:, 4:7]
    return gas[:, :5].sum(axis=0)+np.r_[m.sum(), m@v, .5*m@(v*v).sum(axis=1)]


def kick(frame, dt):
    g, p = frame["gas"].copy(), frame["dm"].copy()
    initial = g[:, 1:4].copy()
    g[:, 1:4] += (.5*dt)*g[:, :1]*g[:, 5:8]
    g[:, 4] += .5*np.sum(g[:, 1:4]**2-initial**2, axis=1)/g[:, 0]
    p[:, 4:7] += (.5*dt)*p[:, 7:10]
    return g, p


class Replay:
    def __init__(self, case, level, *, legacy=False):
        self.windows = 1 if legacy or case in FIRST else 2
        if legacy:
            motion, rule = case.split("-")
            require(motion in MOTIONS and rule in METHODS, "legacy method")
            self.n = self.m = self.p = 4
        else:
            require(case in CASES or case in FIRST, "registered grid")
            motion, rule, grid = case.removesuffix("-sub2").split("-")
            self.n, self.m = GRIDS[grid]
            self.p = 8
        require(level in LEVELS, "registered step")
        self.case, self.level, self.rule = case, level, rule
        self.dt, self.speed = H/level, (1/8 if motion == "drift" else 0.)
        self.shape = (self.n,)*3
        self.errors = {}

    def check(self, key, residual, tol=TOL):
        worst = float(np.max(np.abs(residual)))
        require(np.isfinite(worst) and worst <= tol, key)
        self.errors[key] = max(worst, self.errors.get(key, 0.))

    def block(self, tag, count, cols):
        rows = np.empty((count, cols))
        for i in range(count):
            row = self.trace.take(tag)
            require(row[0] == str(i), "permanent order")
            rows[i] = numbers(row[1:], cols)
        return rows

    def endpoint(self, i):
        index, time, *v = numbers(self.trace.take("ENDPOINT"), 10)
        require((index, time) == (i, i*self.dt) and min(v[5:]) >= 0, "endpoint")
        self.check("magnetic divergences", v[5:])
        return np.array(v[:5]), self.block("STATE", self.p**3, 6), v[5:]

    def sample(self, i, call):
        t = (i+call)*self.dt
        index, which, stamp, pair, potential = numbers(self.trace.take("SAMPLE"), 5)
        require((index, which, stamp) == (i, call, t), "gravity clock")
        p = self.block("PART", self.p**3, 13)
        g = self.block("GAS", self.n**3, 10)
        require(np.all(g[:, [0, 8, 9]] > 0) and np.all(p[:, 0] > 0), "positive state")
        require(np.all((0 <= p[:, 1:4]) & (p[:, 1:4] < 1)), "periodic particle")
        self.check("volume", g[:, 8]-1/self.n**3)
        f = solve(g, p, self.n, self.m, t*self.speed, self.rule)
        a = f["a"]
        self.check("potential", [f["u"]["dd"]-pair, sum(f["u"].values())-potential])
        self.check("gas acceleration", g[:, 5:8]-a["gg"]-a["gd"])
        self.check("particle acceleration", p[:, 7:10]-a["dd"]-a["dg"])
        self.check("particle pairs", p[:, 10:13]-a["dd"])
        self.check("net force", g[:, 0]@g[:, 5:8]+p[:, 0]@p[:, 7:10])
        self.check("reciprocity", [g[:, 0]@a["gg"], p[:, 0]@a["dd"],
                                   g[:, 0]@a["gd"]+p[:, 0]@a["dg"]])
        if self.rule != "spectral":
            for k in range(3):
                momentum = g[:, 1+k].reshape(self.shape)
                jump = plane(f["phi"], k, 1)-f["phi"]
                self.check("adjoint", g[:, 1+k]@a["gd"][:, k]
                           + self.n*np.sum(interpolate(momentum, k, self.rule)*jump))
        return f

    def initial(self, frame):
        g, p = frame["gas"], frame["dm"]
        x = coordinate(self.n)[:, 0]+.5/self.n
        wave = np.sinc(1/self.n)*np.sin(2*np.pi*x)
        rho, v = 1+.12*wave, .125-.06*wave
        zero = np.zeros_like(wave)
        gas = np.column_stack((rho, rho*v, zero, zero, 1.5+.5*rho*v**2+.5*.25**2))
        self.check("initial gas", g[:, :5]-gas/self.n**3)
        self.check("initial pressure", g[:, 9]-1)
        nodes = coordinate(self.p)
        mode = np.cos(2*np.pi*nodes[:, 0])
        particle = np.column_stack(((1+.25*mode)/self.p**3, nodes, np.zeros_like(nodes)))
        self.check("initial particles", p[:, :7]-particle)
        expected = np.zeros_like(frame["a"]["gd"])
        expected[:, 0] = -.5*wave
        target = np.zeros_like(nodes)
        target[:, 0] = .24*mode
        ideal = (-.25/np.pi*np.cos(2*np.pi*coordinate(self.m)[:, 0])).reshape((self.m,)*3)
        clean = dict(frame, pd=ideal)

        def relative(a, b):
            return np.linalg.norm(a-b)/np.linalg.norm(b)
        return dict(gas=relative(frame["a"]["gd"], expected),
                    particles=relative(frame["a"]["dg"], target),
                    potential=relative(frame["pd"], ideal),
                    sampled_rate=slab_work(frame, frame, 1., self.speed, self.rule)[1],
                    analytic_rate=slab_work(clean, clean, 1., self.speed, self.rule)[1],
                    particle_hash=hashlib.sha256(p[:, :7].astype("<f8").tobytes()).hexdigest())

    def transfers(self, i):
        n = self.n
        index, ticks, mixed, gcl = numbers(self.trace.take("SMOOTH"), 4)
        w = self.windows
        require((index, ticks, mixed) == (i, 4*w, 2*w*n**3) and 0 <= gcl <= TOL, "two gas clocks")
        row = numbers(self.trace.take("TRANSFERS"), 5)
        require(row == [i, 0, 3*n**3, 5*w*n**3, 0.], "transfer count")
        b = self.block("MAGNETIC", n**3, 6)
        self.check("longitudinal field", b-[.25, 0., 0., .25, 0., 0.])
        # Normalize the sorted owner keys into one positive face per cell and axis.
        flux = np.full((n**3, 3, 6), np.nan)
        xyz = np.indices(self.shape)[::-1].reshape(3, -1).T
        for _ in range(3*n**3):
            values = self.trace.take("FLOW")
            l, r, *image = map(int, values[:5])
            require(0 <= l < r < n**3 and all(abs(x) <= 1 for x in image), "owner order")
            direction = xyz[r]+n*np.array(image)-xyz[l]
            require(np.abs(direction).sum() == 1, "periodic image")
            k = int(np.argmax(np.abs(direction)))
            sign = direction[k]
            owner = l if sign == 1 else r
            posts = w*(2 if l % 2 or r % 2 else 1)
            require(list(map(int, values[5:10])) == [posts, 1, 1, 0, 0], "face history")
            require(np.isnan(flux[owner, k, 0]), "duplicate face")
            flux[owner, k] = sign*np.array(numbers(values[10:], 6))
        self.check("sweep", flux[:, :, 0]-[self.speed*self.dt/n**2, 0., 0.])
        return b, flux.reshape(self.shape+(3, 6))

    def transport(self, a, b, field, flux):
        opened, drifting = kick(a, self.dt)
        closed, final = kick(b, self.dt)
        drift = drifting[:, 1:4]+self.dt*drifting[:, 4:7]-b["dm"][:, 1:4]
        self.check("particle drift", drift-np.rint(drift))
        self.check("particle mass and velocity", (drifting-b["dm"])[:, [0, 4, 5, 6]])
        net = sum(f-plane(f, k, -1) for k, f in enumerate(np.moveaxis(flux, 3, 0))).reshape(-1, 6)
        self.check("volume closure", opened[:, 8]+net[:, 0]-b["gas"][:, 8])
        self.check("gas integrals", opened[:, :5]-net[:, 1:]-b["gas"][:, :5])
        for g, j in ((a["gas"], 0), (opened, 0), (b["gas"], 3), (closed, 3)):
            internal = g[:, 4]-.5*np.sum(g[:, 1:4]**2, axis=1)/g[:, 0]
            pressure = (internal/g[:, 8]-.5*np.sum(field[:, j:j+3]**2, axis=1))*(2/3)
            require(np.all(pressure > 0), "positive pressure")
            self.check("gas pressure", pressure-g[:, 9])
        return closed, final

    def budget(self, a, b, closed, flux, applied):
        dt, n = self.dt, self.n
        work = dict.fromkeys(("gd", "gg", "dd", "dg"), 0.)
        central = []
        for f in (a, b):
            g, p = f["gas"], f["dm"]
            gas_mid = g[:, 1:4]+dt/4*g[:, :1]*g[:, 5:8]
            dm_mid = p[:, :1]*(p[:, 4:7]+dt/4*p[:, 7:10])
            central.append(gas_mid.reshape(self.shape+(3,))*n**3)
            for tag in work:
                q = gas_mid if tag.startswith("g") else dm_mid
                work[tag] += dt/2*np.sum(q*f["a"][tag])
        self.check("kick work", sum(work.values())-applied)
        mean = (a["pd"]+b["pd"])/2
        left, right = (frame["box"].gather(mean) for frame in (a, b))
        psi = (left+right)/2
        mass = ((a["gas"][:, 0]+b["gas"][:, 0])/2).reshape(self.shape)
        shape = np.sum(mass*(right-left))
        flow = 0.
        matched = lab = swept = 0.
        for k in range(3):
            jump = plane(psi, k, 1)-psi
            flow += np.sum(flux[..., k, 1]*jump)
            swept -= np.sum(flux[..., k, 0]*interpolate(mass*n**3, k, self.rule)*jump)
            for momentum, frame in zip(central, (a, b), strict=True):
                rate = .5*dt/n**2*interpolate(momentum[..., k], k, self.rule)
                lab += np.sum(rate*jump)
                matched += np.sum(rate*(plane(frame["phi"], k, 1)-frame["phi"]))
        gd = work["gd"]+flow+shape
        terms = dict(force=work["gd"]+matched, flux=flow-lab-swept,
                     temporal=lab-matched, motion=swept+shape)
        if self.rule != "spectral":
            self.check("force work", terms["force"])
        self.check("gas transport", sum(terms.values())-gd)
        slab, motion = slab_work(a, b, dt, self.speed, self.rule)
        self.check("slab", [slab-shape, motion-terms["motion"]], 1e-12)
        avg = (a["pg"]+b["pg"])/2
        dg = work["dg"]+a["dm"][:, 0]@(b["pts"].gather(avg)-a["pts"].gather(avg))
        gg, dd = (work[tag]+b["u"][tag]-a["u"][tag] for tag in ("gg", "dd"))
        change = applied+sum(b["u"].values())-sum(a["u"].values())
        self.check("energy budget", gg+gd+dg+dd-change)
        return dict(total=change, gg=gg, gd=gd, dg=dg, dd=dd, **terms, kick=work["gd"],
                    shape=shape, mass=flow, entropy=mean_entropy(closed)-mean_entropy(a["gas"]))

    def measure(self, raw):
        text = raw.decode("ascii")
        n = self.level
        self.trace = Trace(text, n)
        require(len(self.trace.digest) == 64, "restart digest")
        header = self.trace.take("WAVE")
        require(header[:2] == [self.case, str(n)] and numbers(header[2:], 1) == [self.dt],
                "case and step")
        start, particles, div = self.endpoint(0)
        frames, intervals = [div], []
        for i in range(2*n):
            a, b = [self.sample(i, call) for call in (0, 1)]
            before = total(a["gas"], a["dm"])
            if i == 0:
                initial = self.initial(a)
                self.check("opening totals", before-start)
                self.check("opening particles", a["dm"][:, 1:7]-particles)
                energy0 = start[4]+sum(a["u"].values())
                entropy0 = mean_entropy(a["gas"])
            else:
                self.check("gas continuity", a["gas"][:, :5]-closed[:, :5])
                self.check("gas pressure continuity", a["gas"][:, 9]-closed[:, 9])
                self.check("particle continuity", a["dm"][:, :7]-final[:, :7])
            field, flux = self.transfers(i)
            closed, final = self.transport(a, b, field, flux)
            row = self.trace.take("WINDOW")
            index, calls, reviews, peak0, peak1, applied = numbers(row[:6], 6)
            require((index, calls, reviews) == (i, 2, 0), "window order")
            peaks = [np.max(np.abs(f["gas"][:, 5:8])) for f in (a, b)]
            self.check("peak force", np.subtract(peaks, [peak0, peak1]))
            residual = np.array(numbers(json.loads(" ".join(row[6:])), 5))
            after = total(closed, final)
            delta = after-before
            delta[4] -= applied
            self.check("conservation", [delta, residual, delta-residual])
            intervals.append(self.budget(a, b, closed, flux, applied))
            if (i+1) % n == 0:
                end, particles, div = self.endpoint(i+1)
                self.check("endpoint totals", after-end)
                self.check("endpoint particles", final[:, 1:7]-particles)
                frames.append(div)
        require(next(self.trace.rows, None) is None, "trailing record")
        sums = {k: sum(q[k] for q in intervals) for k in intervals[0]}
        self.check("full energy", end[4]+sum(b["u"].values())-energy0-sums["total"])
        self.check("full entropy", mean_entropy(closed)-entropy0-sums["entropy"])
        return dict(case=self.case, level=n, trace=sha(raw), digest=self.trace.digest,
                    initial=initial, divergence=frames, intervals=intervals,
                    totals=sums, errors=self.errors,
                    entropy_decreases=sum(int(q["entropy"] < -TOL) for q in intervals))
