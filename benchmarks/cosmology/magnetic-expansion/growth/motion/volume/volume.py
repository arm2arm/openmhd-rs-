"""Independent shell quadrature and volume-work decomposition for the C2 guide."""
from functools import lru_cache
import math
from math import fsum, tau
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if not (HERE/"motion.py").is_file():
    sys.path.insert(0, str(HERE.parent))
import motion as m
from motion import require

# Positive half of a five-node Gauss-Legendre rule plus its reflection.
ROOT = math.sqrt(10/7)
RULE = [(0., 128/225)]
for sign in (-1, 1):
    abscissa = math.sqrt(5+sign*2*ROOT)/3
    weight = (322-sign*13*math.sqrt(70))/900
    RULE.extend([(-abscissa, weight), (abscissa, weight)])


@lru_cache(maxsize=16384)
def kernel(dx, radius):
    """Average a shell potential, its integral and its double integral."""
    require(0 < radius < .5, "spline radius")
    s = math.remainder(dx, 1.)
    t = abs(s)
    boundaries = sorted({0., .5, 1., min(1., t/radius)})
    potential, first, second = [], [], []
    for lo, hi in zip(boundaries, boundaries[1:]):
        h = (hi-lo)*.5
        for node, w in RULE:
            q = lo+h*(1+node)
            density = 32*q*q*(1-6*q*q+6*q**3) if q < .5 else 64*q*q*(1-q)**3
            b = radius*q
            c = 1/6+b*b/3
            dm = tau*w*h*density
            if t < b:
                v = .5*(b+t*t/b)
                a = t*b/2+t**3/(6*b)
                j = t*t*b/4+t**4/(24*b)
            else:
                v = t
                a = t*t/2+b*b/6
                j = t**3/6+t*b*b/6-b**3/24
            potential.append(dm*(v-t*t-c))
            first.append(dm*(a-t**3/3-c*t))
            second.append(dm*(j-t**4/12-c*t*t/2))
    return fsum(potential), (-1 if s < 0 else 1)*fsum(first), fsum(second)


def dot(a, b):
    return fsum(x*y for x, y in zip(a, b, strict=True))


def solve(slabs, masses, dark_x, eps):
    """Build the gas binding matrix and all three projected fields in unit coordinates."""
    n = len(slabs)
    require(n == len(masses) == len(dark_x) and n > 0 and min(masses) > 0
            and all(0 <= p < 1 for p in dark_x) and all(hi > lo for lo, hi in slabs)
            and max(abs(math.remainder(hi-slabs[(i+1) % n][0], 1.))
                    for i, (_, hi) in enumerate(slabs)) < 1.e-12
            and abs(fsum(hi-lo for lo, hi in slabs)-1.) < 1.e-12, "invalid slab inputs")
    R = 2.8*eps
    dm = m.DM/n
    gg, gd, dg, matrix = [], [], [], []
    dark_g, dark_p = [[] for _ in slabs], [[] for _ in slabs]
    for (lo, hi), mass in zip(slabs, masses, strict=True):
        w = hi-lo
        forces, potentials = [], []
        for left, right in slabs:
            inv = 1/(w*(right-left))
            # Integrate with the source as the independent coordinate.
            a, b = kernel(hi-left, R), kernel(lo-left, R)
            c, d = kernel(hi-right, R), kernel(lo-right, R)
            forces.append(inv*fsum([-a[1], b[1], c[1], -d[1]]))
            potentials.append(inv*fsum([a[2], -b[2], -c[2], d[2]]))
        gg.append((dot(masses, forces), dot(masses, potentials)))
        matrix.append(potentials)
        forces, potentials = [], []
        for j, x in enumerate(dark_x):
            a, b = kernel(hi-x, R), kernel(lo-x, R)
            g, p = (b[0]-a[0])/w, (a[1]-b[1])/w
            forces.append(dm*g)
            potentials.append(dm*p)
            dark_g[j].append(-mass*g)
            dark_p[j].append(mass*p)
        gd.append((fsum(forces), fsum(potentials)))
    dg = [(fsum(g), fsum(p)) for g, p in zip(dark_g, dark_p, strict=True)]
    return dict(gg=gg, gd=gd, dg=dg, matrix=matrix, masses=masses,
                gas_energy=.5*dot(masses, [p for _, p in gg]),
                cross_energy=dot(masses, [p for _, p in gd]),
                phi=[a[1]+b[1] for a, b in zip(gg, gd, strict=True)])


def compare(model, recorded, tree, short, energy):
    """Compare every force and potential, including both sides of the cross force."""
    masses = model["masses"]
    require(len(recorded) == len(masses) and all(len(r) == 10 for r in recorded), "row count")
    g_error, p_error = 0., 0.
    for field, column in (("gg", 2), ("gd", 4), ("dg", 6)):
        for (g, p), row in zip(model[field], recorded, strict=True):
            g_error = max(g_error, abs(g-row[column]))
            p_error = max(p_error, abs(p-row[column+1]))
    net = abs(dot(masses, [r[2]+r[4] for r in recorded])+
              m.DM*fsum(r[6] for r in recorded)/len(masses))
    e_error = max(abs(energy[0]-model["gas_energy"]), abs(energy[1]-model["cross_energy"]),
                  abs(tree-short-fsum(energy)), abs(energy[1]-m.DM*fsum(
                      r[7] for r in recorded)/len(masses)))
    require(max(g_error, p_error) < 1.e-10 and max(e_error, net) < 1.e-12,
            f"volume field mismatch {g_error} {p_error} {e_error} {net}")
    return dict(force=g_error, potential=p_error, binding=e_error, net=net)


def balance(old, new, a, b, face_work):
    """Resolve the potential change into moving kernels and actual mass redistribution."""
    left, right = old["masses"], new["masses"]
    terms = list(zip(left, right, old["phi"], new["phi"], strict=True))
    transfer = .5*fsum((v-u)*(p+q) for u, v, p, q in terms)
    work = -.5*fsum((v-u)*(a*p+b*q) for u, v, p, q in terms)
    def at(state):
        gg = dot(left, [dot(r, right) for r in state["matrix"]])
        gd = fsum((u+v)*q for (u, v, _, _), (_, q) in zip(terms, state["gd"], strict=True))
        return .5*(gg+gd)
    geometry = at(new)-at(old)
    change = fsum(new[k]-old[k] for k in ("gas_energy", "cross_energy"))
    error = abs(change-geometry-transfer)
    require(max(error, abs(work-face_work)) < 1.e-12, "moving potential or face work")
    return dict(change=change, geometry=geometry, transfer=transfer, work=work,
                face_error=abs(work-face_work), split_error=error)
