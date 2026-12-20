"""Centered helical mode of the W40 point potential on each measured mesh."""
import cmath
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent/"cleaning"), str(HERE.parent.parent/"events"),
                str(HERE.parents[3]/"scripts")]
from advective import GUIDE, error
from diagnose_harmonic import fit, transverse
from oblique_wave import E1, E2, LENGTH, point
from origin import BOOSTS
from replay import require
from review_initial import LOCAL_LIMIT
from scalar import POTENTIAL

RATES = ("guide", "gradient", "distortion", "electromotive", "donor")
SOURCES = (*RATES, "screen")
TERMS = (*SOURCES, "volume", "centroid", "rotation", "residual")


def words(z):
    return [float(z.real), float(z.imag)]


def read(pair):
    require(type(pair) is list and len(pair) == 2 and
            all(type(v) is float and math.isfinite(v) for v in pair), "complex scalar")
    return complex(*pair)


def signed_sum(data):
    data = list(data)
    return complex(math.fsum(x.real for x in data), math.fsum(x.imag for x in data))


def harmonic(x):
    return x @ E2 + 1j*(x @ E1)


def projector(volume, ref):
    """The measured field is centered independently of the point reference."""
    require(np.all(volume > 0) and np.isfinite(volume).all(), "positive volumes")
    w = volume/volume.sum()
    r = ref-w @ ref
    power = w @ abs(r)**2
    require(math.isfinite(power) and power > 0, "positive reference power")
    dual = w*r.conjugate()/power

    def apply(a):
        u = harmonic(a)
        return complex(dual @ (u-w @ u))

    return apply


class Frame:
    def __init__(self, label, time, points, volume, state, reference):
        wave, number = label.split("-")
        self.parallel = int(wave == "standing")
        boost = np.array(BOOSTS[int(number)])
        self.velocity = boost+self.parallel*GUIDE
        self.position = points-time*boost
        self.time, self.volume, self.a = time, volume, state[:, POTENTIAL]
        expected = self.exact(time)
        self.reference_error = error(reference-expected, "point potential", LOCAL_LIMIT)
        self.ref = harmonic(expected)
        self.apply = projector(volume, self.ref)
        self.c = self.apply(self.a)
        self.constant = error(abs(self.apply(np.ones_like(self.a))), "constant gauge", LOCAL_LIMIT)
        self.identity = error(abs(self.apply(expected)-1), "reference response", LOCAL_LIMIT)
        w = volume/volume.sum()
        x, y = self.a-w @ self.a, expected-w @ expected
        result = fit([(v, transverse(b), transverse(r), a)
                      for v, b, r, a in zip(w, x, y, (x-y) @ GUIDE)])
        self.independent = error(abs(self.c-complex(result["in_phase"], result["quadrature"])),
                                 "independent projection", LOCAL_LIMIT)

    def exact(self, time):
        return np.array([point(p, time, self.parallel)["potential"] for p in self.position])


def reference_change(old, new):
    """Advance the co-moving centroid and volume in both orders, then advance time."""
    projected = harmonic(new.exact(old.time))
    omega = math.tau*LENGTH*(1-new.parallel)*(new.time-old.time)
    rotation = cmath.exp(1j*omega)
    error(abs(projected*rotation-new.ref), "moving point reference", LOCAL_LIMIT)
    x10 = projector(new.volume, old.ref)(old.a)
    x01 = projector(old.volume, projected)(old.a)
    x11 = projector(new.volume, projected)(old.a)
    x1 = new.apply(old.a)
    error(abs(x1*rotation-x11), "reference rotation", LOCAL_LIMIT)
    return list(map(words, (x10, x01, x11, x1)))


def stage(values, velocity, apply):
    """Retain the six signed fields in recorder units until replay applies the clock."""
    require(values.shape == (512, 30) and np.isfinite(values).all(), "signed stage")
    u = values[:, :3]
    guide = np.cross(u-velocity, GUIDE)
    total, distortion, electric, donor, raw, screen = np.split(values[:, 12:], 6, axis=1)
    terms = [guide, total-guide, distortion, electric, donor, screen]
    gap = error(sum(terms[:-1])-raw, "raw rate")
    projected = {k: words(apply(x)) for k, x in zip((*SOURCES, "raw"), (*terms, raw))}
    return projected, gap, raw, screen


def interval(old, new, predictor, dt, old_rates, star_rates):
    first, a, r0, z0 = stage(old_rates, old.velocity, new.apply)
    star, b, rs, zs = stage(star_rates, new.velocity, new.apply)
    trial = old.a+dt*r0+z0
    accepted = old.a+.5*dt*(r0+rs)+.5*z0+zs
    delta = new.a-accepted
    checks = dict(rate=max(a, b), predictor=error(predictor-trial, "predictor"),
                  corrector=error(delta, "corrector"),
                  omit=float(np.max(abs(delta+zs))), double=float(np.max(abs(delta-zs))),
                  constant=max(old.constant, new.constant), identity=max(old.identity, new.identity),
                  independent=max(old.independent, new.independent),
                  point=max(old.reference_error, new.reference_error))
    return dict(before=words(old.c), after=words(new.c), mixed=reference_change(old, new),
                predictor=words(new.apply(predictor)), old=first, star=star,
                residual=words(new.apply(delta)), checks=checks)


def motion(c0, mixed):
    a, b, c, after = map(read, mixed)
    return dict(volume=.5*((a-c0)+(c-b)), centroid=.5*((b-c0)+(c-a)), rotation=after-c), after


def rates(row):
    require(set(row) == {*SOURCES, "raw"}, "stage term inventory")
    projected = {k: read(z) for k, z in row.items()}
    error(abs(signed_sum(projected[k] for k in RATES)-projected["raw"]), "projected raw", LOCAL_LIMIT)
    return projected


def contributions(row, dt):
    """Compute each stage's complex contribution and check both signed updates."""
    require(type(dt) is float and math.isfinite(dt) and dt > 0., "positive step")
    c0, c1 = read(row["before"]), read(row["after"])
    changes, start = motion(c0, row["mixed"])
    first, star = rates(row["old"]), rates(row["star"])
    euler = start + dt*first["raw"] + first["screen"]
    error(abs(euler-read(row["predictor"])), "projected predictor", LOCAL_LIMIT)
    actions = {}
    for key, stage_data, factor in (("old", first, .5), ("star", star, 1.)):
        actions[key] = {k: .5*dt*stage_data[k] for k in RATES}
        actions[key]["screen"] = factor*stage_data["screen"]
    changes.update({k: actions["old"][k]+actions["star"][k] for k in SOURCES})
    changes["residual"] = read(row["residual"])
    gap = error(abs(signed_sum(changes.values())-(c1-c0)), "projected corrector", LOCAL_LIMIT)
    return changes, actions, gap


def allocate(c0, c1, changes):
    """Finite gain and integrated phase on the segment from c0 to c1."""
    delta = c1-c0
    error(abs(signed_sum(changes.values())-delta), "complex closure", LOCAL_LIMIT)
    if abs(delta) >= .5*abs(c0):
        return None
    scale = np.log1p(delta/c0)/delta if delta else 1./c0
    gain = (c0+c1).conjugate()/(abs(c0)+abs(c1))
    parts = {k: ((gain*v).real, float((scale*v).imag)) for k, v in changes.items()}
    error(abs(math.fsum(x[0] for x in parts.values())-(abs(c1)-abs(c0))), "gain closure", LOCAL_LIMIT)
    error(abs(math.fsum(x[1] for x in parts.values())-cmath.phase(c1/c0)), "phase closure", LOCAL_LIMIT)
    return parts
