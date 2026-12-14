"""Spectral PM replay on a periodic product of moving Voronoi planes."""
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from mesh import Boxes, Points, coordinate, fourier, interpolate, interval_weights, plane, require
from replay import GRIDS, TOL, Replay, kick, mean_entropy, numbers

SOURCE = "643fc64d52b16e081565f96c172ff1a9d4d8c427"
GRIDS_DM = (*GRIDS, "g8p8d16", "g8p16d16")
CASES = tuple(f"{motion}-spectral-{grid}-sub2"
              for grid in GRIDS_DM for motion in ("drift", "fluid"))


def faces(x):
    """Lift the last positive face through x = 1."""
    require(np.all(np.diff(x) > 0) and 0 <= x[0] and x[-1] < 1, "generator order")
    return .5*(x+np.r_[x[1:], x[0]+1.])


def weights(edges, m):
    """Integrate the periodic linear tents between successive Voronoi faces."""
    result = np.zeros((len(edges)-1, m))
    for i, (lo, hi) in enumerate(zip(m*edges[:-1], m*edges[1:], strict=True)):
        require(hi > lo, "nonpositive width")
        for j in range(int(np.floor(lo)), int(np.ceil(hi))):
            a, b = max(j, lo), min(j+1, hi)
            right = .5*((b-j)**2-(a-j)**2)
            result[i, j % m] += (b-a-right)/(hi-lo)
            result[i, (j+1) % m] += right/(hi-lo)
    return result


class Planes(Boxes):
    def __init__(self, x, m):
        self.n, self.m = len(x), m
        self.front = faces(x)
        edges = np.r_[self.front[-1]-1., self.front]
        self.volume = np.diff(edges)/self.n**2
        self.x = weights(edges, m)
        self.yz = interval_weights(self.n, m, 0.)

    def area(self, k):
        return 1/self.n**2 if k == 0 else self.n*self.volume

    def slab(self, grid, end):
        # The registered positive sweeps stay between two PM knots in x.
        # Integrate each transverse sub-brick separately at its midpoint.
        n, m = self.n, self.m
        j = np.arange(1, n+1)*(m//n)
        require(np.all((j <= m*self.front) & (self.front <= end) & (m*end < j+1)),
                "sweep outside registered knot interval")
        t = .5*m*(self.front+end)-j
        value = (1-t)*grid[:, :, j % m]+t*grid[:, :, (j+1) % m]
        for k in (0, 1):
            value = .5*(value+np.roll(value, -1, axis=k))
        return value.reshape(n, m//n, n, m//n, n).mean(axis=(1, 3))


def plane_speed(x, gas, h):
    """One predictive Lloyd correction after taking the x-plane means."""
    n = len(x)
    def mean(q):
        return q.reshape(-1, n).mean(axis=0)

    u = mean(gas[:, 8]*gas[:, 1]/gas[:, 0])/mean(gas[:, 8])
    cap = .1*np.sqrt((5/3)*gas[:, 9]*gas[:, 8]/gas[:, 0]).min()/np.sqrt(3.)
    predicted = x+h*u
    right = faces(predicted)
    centroid = .5*(right+np.r_[right[-1]-1., right[:-1]])
    return u+np.clip((centroid-predicted)/h, -cap, cap)


def slab_terms(q, slab, rho, psi):
    # For I = V*psi, delta I = mean(V)*delta psi + mean(psi)*delta V.
    # q is signed volume through the front face. The second term removes
    # the contribution from the changing denominator of the cell average.
    integral = q*slab
    shape = np.sum(rho*(integral-plane(integral, 0, -1)-psi*(q-np.roll(q, 1))))
    motion = np.sum(q*(rho-plane(rho, 0, 1))*(slab-.5*(psi+plane(psi, 0, 1))))
    return shape, motion


def solve_planes(gas, dm, box):
    n, m = box.n, box.m
    pts, pm = Points(dm[:, 1:4], m), fourier(m)
    mass = gas[:, 0].reshape((n,)*3)
    g, p = box.deposit(mass), pts.deposit(dm[:, 0])
    pg, pd = pm.potential(g), pm.potential(p)
    u = dict(gg=.5*np.sum(g*pg), gd=np.sum(g*pd),
             dd=.5*np.sum(p*pd)-pts.diagonal(pm.kernel, dm[:, 0]))
    gg, dd = pm.acceleration(pg, box), pm.acceleration(pd, pts)
    phi = box.gather(pd)
    gd, dg = pm.acceleration(pd, box), pm.acceleration(pg, pts)
    return dict(gas=gas, dm=dm, box=box, pts=pts, pg=pg, pd=pd, phi=phi,
                a=dict(gg=gg, gd=gd, dg=dg, dd=dd), u=u)


class Wave(Replay):
    def __init__(self, case, level):
        require(case in CASES, "registered moving wave")
        super().__init__(case.replace("fluid-", "drift-").replace("d16-", "-"), level)
        self.case = case
        self.p = 16 if "d16-" in case else 8
        self.plane_posts = case.startswith("fluid-")
        self.grid = coordinate(self.n)+.5/self.n
        self.motion = []

    def plane_sample(self, i, call):
        t = (i+call)*self.dt
        index, which, stamp, pair, potential = numbers(self.trace.take("SAMPLE"), 5)
        require((index, which, stamp) == (i, call, t), "gravity clock")
        p = self.block("PART", self.p**3, 13)
        g = self.block("GAS", self.n**3, 10)
        require(np.all(g[:, [0, 8, 9]] > 0) and np.all(p[:, 0] > 0), "positive state")
        require(np.all((0 <= p[:, 1:4]) & (p[:, 1:4] < 1)), "periodic particle")
        n = self.n
        site = self.block("SITE", n**3, 6)
        self.check("transverse positions", site[:, 1:3]-self.grid[:, 1:3])
        self.check("transverse velocities", site[:, 4:])
        self.check("common planes", site.reshape(-1, n, 6)[:, :, [0, 3]]-site[:n, [0, 3]])
        box = Planes(site[:n, 0], self.m)
        self.check("volume", g[:, 8].reshape(self.shape)-box.volume)
        f = dict(solve_planes(g, p, box), site=site)
        a = f["a"]
        self.check("potential", [f["u"]["dd"]-pair, sum(f["u"].values())-potential])
        self.check("gas acceleration", g[:, 5:8]-a["gg"]-a["gd"])
        self.check("particle acceleration", p[:, 7:10]-a["dd"]-a["dg"])
        self.check("particle pairs", p[:, 10:13]-a["dd"])
        self.check("net force", g[:, 0]@g[:, 5:8]+p[:, 0]@p[:, 7:10])
        self.check("reciprocity", [g[:, 0]@a["gg"], p[:, 0]@a["dd"],
                                   g[:, 0]@a["gd"]+p[:, 0]@a["dg"]])
        return f

    def sample(self, i, call):
        if not self.plane_posts:
            return super().sample(i, call)
        f = self.plane_sample(i, call)
        site = f["site"]
        if not call:
            if i == 0:
                self.check("initial sites", site[:, :3]-self.grid)
                self.check("initial staging", site[:, 3]-.125)
            else:
                self.check("site continuity", site-self.last)
            self.opening = f
        else:
            n, h = self.n, .5*self.dt
            x = self.opening["site"][:n, 0]
            speed = plane_speed(x, kick(self.opening, self.dt)[0], h)
            final = site[:n, 3]
            self.check("first Lloyd velocity", (site[:n, 0]-x)/h-final-speed)
            refresh = np.max(np.abs(final-speed))
            width = f["box"].volume*n**3
            require(refresh > 1e-10 and np.ptp(width) > 1e-10, "missing deformation or refresh")
            self.motion.append(dict(min_width=width.min(), max_width=width.max(),
                                    refresh=refresh, min_speed=final.min(), max_speed=final.max()))
            self.swept = (f["box"].front-self.opening["box"].front)/n**2
            self.last = site
        return f

    def initial(self, frame):
        if not self.plane_posts:
            return super().initial(frame)
        # Uniform at t = 0. Reuse the frozen analytic gas and particle
        # comparisons, then replace the rigid-motion rates with plane rates.
        values = super().initial(dict(frame, box=Boxes(self.n, self.m, 0.)))
        box = frame["box"]
        u = plane_speed(frame["site"][:self.n, 0], frame["gas"], .5*self.dt)
        q = .5*(u+np.roll(u, -1))/self.n**2
        rho = frame["gas"][:, 0].reshape(self.shape)/box.volume

        def rate(pd):
            return slab_terms(q, box.slab(pd, box.front), rho, box.gather(pd))[1]
        ideal = -.25/np.pi*np.cos(2*np.pi*coordinate(self.m)[:, 0])
        values.update(sampled_rate=rate(frame["pd"]), analytic_rate=rate(ideal.reshape((self.m,)*3)))
        return values

    def sweep(self, flux):
        self.check("sweep", flux[:, 0, 0].reshape(self.shape)-self.swept, 1e-12)
        self.check("transverse sweep", flux[:, 1:, 0], 1e-12)

    def transport(self, a, b, field, flux):
        for k in (1, 2):
            signed = flux[..., k, :]
            self.check("transverse cancellation", signed-plane(signed, k, -1))
        return super().transport(a, b, field, flux)

    def post_count(self):
        return (6 if self.plane_posts else 5)*self.windows*self.n**3

    def face_posts(self, l, r):
        return self.windows*(2 if self.plane_posts or l % 2 or r % 2 else 1)

    def transfers(self, i):
        if not self.plane_posts:
            return super().transfers(i)
        n = self.n
        index, ticks, mixed, gcl = numbers(self.trace.take("SMOOTH"), 4)
        w = self.windows
        require((index, ticks, mixed) == (i, 4*w, 2*w*n**3) and 0 <= gcl <= TOL, "two gas clocks")
        row = numbers(self.trace.take("TRANSFERS"), 5)
        require(row == [i, 0, 3*n**3, self.post_count(), 0.], "transfer count")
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
            posts = self.face_posts(l, r)
            require(list(map(int, values[5:10])) == [posts, 1, 1, 0, 0], "face history")
            require(np.isnan(flux[owner, k, 0]), "duplicate face")
            flux[owner, k] = sign*np.array(numbers(values[10:], 6))
        self.sweep(flux)
        return b, flux.reshape(self.shape+(3, 6))

    def transport_terms(self, a, b, central, mass, psi, flux):
        rho = mass/(.5*(a["box"].volume+b["box"].volume))
        flow = 0.
        matched = lab = swept = 0.
        for k in range(3):
            jump = plane(psi, k, 1)-psi
            flow += np.sum(flux[..., k, 1]*jump)
            swept -= np.sum(flux[..., k, 0]*interpolate(rho, k, self.rule)*jump)
            for momentum, frame in zip(central, (a, b), strict=True):
                rate = .5*self.dt*frame["box"].area(k)*interpolate(momentum[..., k], k, self.rule)
                lab += np.sum(rate*jump)
                matched += np.sum(rate*(plane(frame["phi"], k, 1)-frame["phi"]))
        value = a["box"].slab(.5*(a["pd"]+b["pd"]), b["box"].front)
        slab, motion = slab_terms(self.swept, value, rho, psi)
        return flow, swept, lab, matched, slab, motion

    def budget(self, a, b, closed, flux, applied):
        if not self.plane_posts:
            return super().budget(a, b, closed, flux, applied)
        dt = self.dt
        work = dict.fromkeys(("gd", "gg", "dd", "dg"), 0.)
        central = []
        for f in (a, b):
            g, p = f["gas"], f["dm"]
            gas_mid = g[:, 1:4]+dt/4*g[:, :1]*g[:, 5:8]
            dm_mid = p[:, :1]*(p[:, 4:7]+dt/4*p[:, 7:10])
            density = gas_mid.reshape(self.shape+(3,))/np.asarray(f["box"].volume)[..., None]
            central.append(density)
            for tag in work:
                q = gas_mid if tag.startswith("g") else dm_mid
                work[tag] += dt/2*np.sum(q*f["a"][tag])
        self.check("kick work", sum(work.values())-applied)
        mean = (a["pd"]+b["pd"])/2
        left, right = (frame["box"].gather(mean) for frame in (a, b))
        psi = (left+right)/2
        mass = ((a["gas"][:, 0]+b["gas"][:, 0])/2).reshape(self.shape)
        shape = np.sum(mass*(right-left))
        flow, swept, lab, matched, slab, motion = self.transport_terms(
            a, b, central, mass, psi, flux)
        gd = work["gd"]+flow+shape
        terms = dict(force=work["gd"]+matched, flux=flow-lab-swept,
                     temporal=lab-matched, motion=swept+shape)
        self.check("gas transport", sum(terms.values())-gd)
        self.check("slab", [slab-shape, motion-terms["motion"]], 1e-12)
        avg = (a["pg"]+b["pg"])/2
        dg = work["dg"]+a["dm"][:, 0]@(b["pts"].gather(avg)-a["pts"].gather(avg))
        gg, dd = (work[tag]+b["u"][tag]-a["u"][tag] for tag in ("gg", "dd"))
        change = applied+sum(b["u"].values())-sum(a["u"].values())
        self.check("energy budget", gg+gd+dg+dd-change)
        return dict(total=change, gg=gg, gd=gd, dg=dg, dd=dd, **terms, kick=work["gd"],
                    shape=shape, mass=flow, entropy=mean_entropy(closed)-mean_entropy(a["gas"]))

    def measure(self, raw):
        report = super().measure(raw)
        require(report["entropy_decreases"] == 0, "gas entropy decreased")
        return dict(report, motion=self.motion)
