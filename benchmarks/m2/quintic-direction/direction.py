"""Physical error directions and a bound on every fixed convex blend."""
from fractions import Fraction
from itertools import combinations
import math

import numpy as np

from m2c_polynomial_reference import PLATEAU, SUPPORT
from m2c_reduce_localized_refinement import DIVERGENCES, require
from score_prediction import sensitivity


# The only states admitted to the triangle. A reference-assisted control
# must never be passed as a vertex or substituted for the screened field.
VERTICES = ("cubic", "quintic", "screened")


def cosine(v, a, b):
    def inner(x, y):
        return math.fsum(v*np.sum(x*y, axis=1))
    norm = math.sqrt(inner(a, a)*inner(b, b))
    return inner(a, b)/norm if norm else None


def alignment(centers, v, actual, proxy, withheld):
    x = centers - np.floor(centers) - .5
    r2 = np.sum(x*x, axis=1)
    inner, outer = r2 <= PLATEAU**2, r2 >= SUPPORT**2
    groups = dict(all=np.ones(len(v), dtype=bool), plateau=inner, cutoff=~(inner|outer), exterior=outer)
    return {name: dict(cells=int(mask.sum()), volume=math.fsum(v[mask]),
                       quintic=cosine(v*mask, actual, proxy), withheld=cosine(v*mask, actual, withheld))
            for name, mask in groups.items()}


def change(v, e, delta):
    return math.fsum(v*(np.linalg.norm(e+delta, axis=1)-np.linalg.norm(e, axis=1)))


def signs(v, actual, proxy, delta, uncertainty):
    require(uncertainty.shape == v.shape and np.all(uncertainty >= 0), "reference uncertainty")
    lengths = np.linalg.norm(actual, axis=1)
    ratio = np.divide(uncertainty, lengths, out=(uncertainty > 0).astype(float), where=lengths > 0)
    slope_bound = 2*math.fsum(v*np.minimum(1., ratio)*np.linalg.norm(delta, axis=1))
    result = {}
    for key, evaluate, bound in (("slope", sensitivity, slope_bound),
                                 ("finite", change, 2*math.fsum(v*uncertainty))):
        observed = evaluate(v, actual, delta)
        predicted = evaluate(v, proxy, delta)
        result[key] = dict(predicted=predicted, observed=observed, same_sign=predicted*observed > 0.,
                           uncertainty=bound, resolved=abs(observed) > bound)
    return result


def gram(volume, responses, diagnostic):
    require(set(responses) == set(VERTICES) and diagnostic in DIVERGENCES[:2], "linear vertices")
    require(np.all(volume > 0) and all(x.shape == (len(volume), 3) for x in responses.values()),
            "positive volumes and complete responses")
    # Convert the binary64 inputs before any product, including normalization.
    v = [Fraction(float(t)) for t in volume]
    total = sum(v)
    i = DIVERGENCES.index(diagnostic)
    cols = [[Fraction(float(t)) for t in responses[name][:, i]] for name in VERTICES]
    return [[str(sum(w*a*b for w, a, b in zip(v, x, y))/total) for x in cols] for y in cols]


def minimum(matrix):
    """Minimum of w^T M w on the closed unit 2-simplex, in rational arithmetic."""
    m = [[Fraction(x) for x in row] for row in matrix]
    require(len(m) == 3 and all(len(row) == 3 for row in m)
            and m == [list(row) for row in zip(*m)], "symmetric 3x3 matrix")
    candidates = [m[i][i] for i in range(3)]
    for i, j in combinations(range(3), 2):
        a = m[i][i] - 2*m[i][j] + m[j][j]
        b = m[j][j] - m[i][j]
        if 0 < b < a:
            candidates.append(m[j][j] - b*b/a)
    # Write w=(x,y,1-x-y). For a singular Hessian the minimum
    # either lies on the boundary or is constant along a line to it.
    u, v = (m[2][2]-m[i][2] for i in (0, 1))
    a, b, c = m[0][0]-m[0][2]+u, m[0][1]-m[0][2]+v, m[1][1]-m[1][2]+v
    det = a*c-b*b
    if a > 0 and det > 0:
        x, y = (u*c-b*v)/det, (v*a-b*u)/det
        if x > 0 and y > 0 and x+y < 1:
            candidates.append(m[2][2]-u*x-v*y)
    return min(candidates)


def bound(coarse, fine, tolerance):
    delta = [[Fraction(fine[i][j])-Fraction(coarse[i][j]) for j in range(3)] for i in range(3)]
    best = minimum(delta)
    # A convex combination's RMS is at most the largest vertex RMS.
    def max_rms(matrix):
        return math.sqrt(float(max(Fraction(matrix[i][i]) for i in range(3))))
    allowance = 2*tolerance*(max_rms(coarse)+max_rms(fine)+tolerance)
    return dict(minimum_exact=str(best), minimum=float(best), excludes_decrease=best >= 0,
                response_sensitivity=allowance, above_sensitivity=best > allowance)
