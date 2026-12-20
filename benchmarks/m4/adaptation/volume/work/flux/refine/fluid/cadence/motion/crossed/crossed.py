"""Audit one crossed-wave trace. See PLAN.md for the registered clocks."""
import argparse
import json
from pathlib import Path
import re

import numpy as np

from product import Product, rates
from moving import Wave, coordinate, interpolate, kick, numbers, plane, require, solve_planes
from replay import Replay, sha

# Suffix, gravity refinement level, four-tick cycles and paths per force step.
CLOCKS = {"B": ("sub1", 2, 1, 1), "D": ("hold2", 2, 2, 1),
          "C": ("sub2", 2, 2, 2), "A": ("sub2", 1, 2, 2)}


class Crossed(Wave):
    def __init__(self, group, label):
        match = re.fullmatch(r"(crossb?)-(fluid|advect)-spectral-g8p16(d16)?", group)
        require(match and label in CLOCKS, "registered method")
        self.correct = match[2] == "fluid"
        require(label != "A" or self.correct, "unregistered timing")
        suffix, level, cycles, self.paths = CLOCKS[label]
        super().__init__("fluid-spectral-g8p16-sub2", level)
        self.windows = cycles
        self.case = group+"-"+suffix
        self.p = 16 if match[3] else 8
        self.mean = np.array([.25 if match[1] == "crossb" else 0., 0., 0.])
        self.xyz = np.indices(self.shape)[::-1].reshape(3, -1).T
        self.diagonal = np.arange(self.n)*(1+self.n+self.n**2)

    def initial(self, frame):
        g, p = frame["gas"], frame["dm"]
        x, y, z = (2*np.pi*self.grid).T
        s = np.sinc(1/self.n)
        rho = 1+.08*s*np.sin(x)+.04*s**3*np.sin(x-y+z)
        vel = np.column_stack((.125-.06*s*np.sin(x), .04*s*np.cos(y), -.02*s*np.sin(z)))
        energy = 1.5+.5*rho*(vel**2).sum(axis=1)+.5*(self.mean@self.mean)
        state = np.column_stack((rho, rho[:, None]*vel, energy))
        self.check("initial gas", g[:, :5]-state/self.n**3)
        self.check("initial pressure", g[:, 9]-1)
        nodes = coordinate(self.p)
        x, y, z = (2*np.pi*nodes).T
        mass = (1+.12*np.cos(x+y)+.08*np.sin(y-z)+.05*np.cos(z))/self.p**3
        self.check("initial particles", p[:, :7]-np.column_stack((mass, nodes, 0*nodes)))
        self.check("initial mass", [g[:, 0].sum()-1, p[:, 0].sum()-1])
        return dict(field=self.mean.tolist(), particles=self.p**3, cells=self.n**3)

    def sample(self, i, call):
        index, stage, stamp, pair, potential = numbers(self.trace.take("SAMPLE"), 5)
        require((index, stage, stamp) == (i, call, (i+call)*self.dt), "force clock")
        p = self.block("PART", self.p**3, 13)
        g = self.block("GAS", self.n**3, 10)
        require(np.all(g[:, [0, 8, 9]] > 0) and np.all(p[:, 0] > 0), "positive state")
        require(np.all((0 <= p[:, 1:4]) & (p[:, 1:4] < 1)), "periodic particle")
        site = self.block("SITE", self.n**3, 6)
        lines = site[self.diagonal]
        for k in range(3):
            self.check("common coordinates", site[:, [k, k+3]]-lines[self.xyz[:, k]][:, [k, k+3]])
        box = Product(lines[:, :3], self.m)
        self.check("volumes", g[:, 8].reshape(self.shape)-box.volume)
        f = dict(solve_planes(g, p, box), site=site, lines=lines)
        a = f["a"]
        self.check("potential", [f["u"]["dd"]-pair, sum(f["u"].values())-potential])
        self.check("gas acceleration", g[:, 5:8]-a["gg"]-a["gd"])
        self.check("particle acceleration", p[:, 7:10]-a["dd"]-a["dg"])
        self.check("particle pairs", p[:, 10:13]-a["dd"])
        self.check("net force", g[:, 0]@g[:, 5:8]+p[:, 0]@p[:, 7:10])
        self.check("reciprocity", [g[:, 0]@a["gg"], p[:, 0]@a["dd"],
                                   g[:, 0]@a["gd"]+p[:, 0]@a["dg"]])
        if call == 0:
            if i:
                self.check("plane continuity", site-self.last)
            else:
                self.check("initial sites", site[:, :3]-self.grid)
                self.check("initial velocities", site[:, 3:]-[.125, 0., 0.])
            self.opening = f
        else:
            self.path(f)
            self.last = site
        return f

    def path(self, frame):
        h = self.dt/self.paths
        old = self.opening["lines"][:, :3]
        end, last = np.split(frame["lines"], 2, axis=1)
        first = rates(old, kick(self.opening, self.dt)[0], h, self.correct)
        self.check("first path", (end-old)/h - (self.paths-1)*last-first)
        left, right = self.opening["box"], frame["box"]
        if self.paths == 1:
            self.check("held velocities", first-last)
            self.swept = left.sweep(right)
        else:
            mid = Product(end-h*last, self.m)
            self.swept = left.sweep(mid)+mid.sweep(right)
        spread = np.ptp(last, axis=0)
        require(spread.min() > .01 and np.ptp(right.width, axis=0).min() > 1e-8,
                "three moving plane families")
        self.motion.append(dict(first=first.tolist(), spread=spread.tolist(),
                                min_width=right.width.min(), max_width=right.width.max()))

    def transfers(self, i):
        n = self.n
        index, ticks, mixed, gcl = numbers(self.trace.take("SMOOTH"), 4)
        w = self.windows
        require((index, ticks, mixed) == (i, 4*w, 2*w*n**3) and 0 <= gcl <= 1e-10,
                "time bins")
        row = numbers(self.trace.take("TRANSFERS"), 5)
        require(row == [i, 0, 3*n**3, 6*w*n**3, 0.], "face census")
        field = self.block("MAGNETIC", n**3, 6)
        self.check("magnetic continuity", field[:, :3]-(self.mean if i == 0 else self.previous))
        self.previous = field[:, 3:]
        if not np.any(self.mean):
            self.check("zero field", field)
        values = np.full((n**3, 3, 6), np.nan)
        for _ in range(3*n**3):
            parts = self.trace.take("FLOW")
            l, r, *image = map(int, parts[:5])
            require(0 <= l < r < n**3 and all(abs(v) <= 1 for v in image), "owner order")
            d = self.xyz[r]+n*np.array(image)-self.xyz[l]
            require(np.abs(d).sum() == 1, "unit neighbour")
            k = int(np.argmax(np.abs(d)))
            owner = l if d[k] > 0 else r
            require(list(map(int, parts[5:10])) == [2*w, 1, 1, 0, 0], "face history")
            require(np.isnan(values[owner, k, 0]), "duplicate face")
            values[owner, k] = d[k]*np.array(numbers(parts[10:], 6))
        flux = values.reshape(self.shape+(3, 6))
        self.check("swept volume", flux[..., 0]-self.swept, 1e-12)
        return field, flux

    def transport(self, a, b, field, flux):
        # Transverse faces exchange gas here. The longitudinal cancellation
        # test in Wave.transport would incorrectly reject these modes.
        return Replay.transport(self, a, b, field, flux)

    def transport_terms(self, a, b, central, mass, psi, flux):
        left, right = a["box"], b["box"]
        rho = 2*mass/(left.volume+right.volume)
        flow = swept = lab = matched = 0.
        for k in range(3):
            jump = plane(psi, k, 1)-psi
            flow += np.sum(flux[..., k, 1]*jump)
            swept -= np.sum(flux[..., k, 0]*interpolate(rho, k, self.rule)*jump)
            for momentum, frame in zip(central, (a, b), strict=True):
                rate = .5*self.dt*frame["box"].area(k)*interpolate(momentum[..., k], k, self.rule)
                lab += np.sum(rate*jump)
                matched += np.sum(rate*(plane(frame["phi"], k, 1)-frame["phi"]))
        # Rebuild the change of unnormalized integrals along coordinate axes.
        # Remove the changing cell denominator with the measured face sweeps.
        field = .5*(a["pd"]+b["pd"])
        integral = left.change_integral(right, field)
        dv = sum(q-plane(q, k, -1) for k, q in enumerate(np.moveaxis(self.swept, -1, 0)))
        self.check("sweep closure", dv-right.volume+left.volume, 1e-12)
        shape = np.sum(rho*(integral-psi*dv))
        return flow, swept, lab, matched, shape, swept+shape


def measure(group, label, raw):
    row = Crossed(group, label).measure(raw)
    require(len(row["motion"]) == len(row["intervals"]) == 2*row["level"], "coverage")
    start = raw.split(b"\n", 1)[1].split(b"\nSAMPLE 0 1 ", 1)[0]
    return dict(row, opening=sha(start), schedule=label)


def compare(group, rows):
    labels = "BDCA" if "-fluid-" in group else "BDC"
    require(set(rows) == set(labels), "incomplete comparison")
    for label in labels:
        row = rows[label]
        suffix, level, _, _ = CLOCKS[label]
        require((row["case"], row["level"], row["schedule"]) == (group+"-"+suffix, level, label),
                "method or step")
        require(row["opening"] == rows["B"]["opening"], "initial state")
    require(rows["B"]["motion"][0]["first"] == rows["D"]["motion"][0]["first"],
            "first held velocities")
    diffs = {"gas": "DB", "restaging": "CD"}
    if "A" in rows:
        diffs["force"] = "BA"
    return {name: {k: rows[x]["totals"][k]-rows[y]["totals"][k] for k in rows[x]["totals"]}
            for name, (x, y) in diffs.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group")
    parser.add_argument("arm", choices=CLOCKS)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.group, args.arm, args.trace.read_bytes()),
                     allow_nan=False, sort_keys=True, indent=2))
