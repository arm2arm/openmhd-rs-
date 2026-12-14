"""Replay both particle resolutions on the same gas mesh and split the particle work."""
from itertools import product
from math import cos, pi, sin, tan
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from mesh import fourier, require
from replay import METHODS, MOTIONS, Replay
from sampling import rates
from test_forces import amplitudes

SOURCE = "71de638e0501b55238540faae04c80fa9410e867"
CASES = tuple(f"{motion}-{rule}-g8p{m}{suffix}-sub2"
              for motion, rule, m, suffix in product(MOTIONS, METHODS, (8, 16), ("", "d16")))


def predict(m, d, rule):
    """Gas sine, particle cosines 1 and 7, potential error, and initial translation rate."""
    require(m in (8, 16) and d in (8, 16) and rule in METHODS, "sampling or force")
    smooth, alias = rates(8, m, rule)
    if d == 8:
        from sampling import potential_error
        gas, first, _ = amplitudes(8, m, rule)
        return gas, first, 0., potential_error(m), smooth+alias

    x, y = pi/m, pi/8
    scale = cos(pi/16)**2 if m == 8 else 1.
    s2 = (sin(y)/y)**2
    response = x/tan(x)
    high = x/tan(7*x)/7
    if rule != "spectral":
        difference = sin(2*y)/(2*y)
        if rule == "linear":
            difference *= 1+sin(y)**2
        response *= difference
        high *= -difference/7
    # Odd particles on the 8³ grid gather from both adjacent force nodes.
    if m == 8:
        high = (1-scale)*response
    return scale*response, s2*scale*response, s2*high, 1-scale, scale*smooth


def diagonal(m, p):
    """Assignment self energy from 27 separable offsets, without pairing CIC corners."""
    phase = (p[:, 1:4]*m) % 1.
    side = phase*(1-phase)
    factors = {0: 1-2*side, 1: side, -1: side}
    kernel = fourier(m).kernel
    weights = p[:, 0]**2
    energy = 0.
    for i, j, k in product((-1, 0, 1), repeat=3):
        q = factors[i][:, 0]*factors[j][:, 1]*factors[k][:, 2]
        energy += kernel[k, j, i]*np.dot(weights, q)
    return .5*energy


class SampleReplay(Replay):
    def __init__(self, case, level):
        require(case in CASES, "registered sampling case")
        super().__init__(case.replace("d16-sub2", "-sub2"), level)
        self.case = case
        self.p = 16 if "d16-sub2" in case else 8

    def initial(self, frame):
        require(len(frame["dm"]) == self.p**3, "particle count")
        result = super().initial(frame)
        g, b, c, error, rate = predict(self.m, self.p, self.rule)
        y = pi/8
        theta = 2*pi*frame["dm"][:, 1]
        centers = 2*y*((np.arange(512) % 8)+.5)
        self.check("gas sine", frame["a"]["gd"][:, 0]+.5*(sin(y)/y)*g*np.sin(centers), 1e-12)
        self.check("particle harmonics", frame["a"]["dg"][:, 0]
                   -.24*(b*np.cos(theta)+c*np.cos(7*theta)), 1e-12)
        self.check("transverse particle force", frame["a"]["dg"][:, 1:], 1e-12)
        self.check("transverse gas force", frame["a"]["gd"][:, 1:], 1e-12)
        self.check("particle potential error", result["potential"]-error, 1e-12)
        self.check("sampled rate", result["sampled_rate"]-(rate if self.speed else 0.), 1e-12)
        self.check("smooth rate", result["analytic_rate"]-
                   (rates(8, self.m, self.rule)[0] if self.speed else 0.), 1e-12)
        return result

    def budget(self, a, b, closed, flux, applied):
        report = super().budget(a, b, closed, flux, applied)
        kick = deposited = own = 0.
        for sign, f in ((-1, a), (1, b)):
            p = f["dm"]
            # Use the saved total and particle-only accelerations for this calculation.
            midpoint = p[:, 4:7]+.25*self.dt*p[:, 7:10]
            kick += .5*self.dt*np.sum(p[:, :1]*p[:, 10:13]*midpoint)
            energy = .5*np.dot(p[:, 0], f["pts"].gather(f["pd"]))
            term = diagonal(self.m, p)
            self.check("particle diagonal", energy-term-f["u"]["dd"], 1e-12)
            deposited += sign*energy
            own += sign*term
        self.check("particle energy split", kick+deposited-own-report["dd"], 1e-12)
        return dict(report, dd_kick=kick, dd_deposited=deposited, dd_diagonal=own)
