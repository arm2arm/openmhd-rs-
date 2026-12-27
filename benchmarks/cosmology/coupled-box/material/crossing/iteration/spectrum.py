"""Largest eigenvalue of the periodic pressure pencil K x = λ M x.

Each layer i connects i to (i+1) mod n, K = Bᵀ diag(weights) B and the
consistent element mass is mᵢ [[2,1],[1,2]]/6. Alternating signs on the
even cycle make K entrywise nonnegative and M a positive definite M-matrix.
After diagonal scaling by 1/sqrt(Mᵢᵢ), M has eigenvalues in [1/2, 3/2].
Testing positive definiteness of λM−K avoids any spectral gap assumption.

The bracket includes a small allowance for binary64 roundoff. It is a
numerical estimate, without directed rounding or rigorous interval bounds.
"""
import math


def _normalize(values):
    """Local sums as scale × span, plus normalized edge couplings."""
    n = len(values)
    scale = [max(values[i-1], x) for i, x in enumerate(values)]
    span = [(values[i-1]/s + values[i]/s) for i, s in enumerate(scale)]
    edges = []
    for i, x in enumerate(values):
        j = (i+1) % n
        edges.append(math.sqrt(x/scale[i]/span[i])*math.sqrt(x/scale[j]/span[j]))
    return scale, span, edges


def _positive(shift, diag, mass, stiffness, factors=None):
    """Cyclic LDLᵀ, retaining the last node as a border until the end."""
    pivot, last = shift-diag[0], shift-diag[-1]
    border = shift*mass[-1]+stiffness[-1]  # magnitude of the negative corner
    for i in range(len(diag)-2):
        if not (pivot > 0 and last > 0):
            return False
        edge = shift*mass[i]+stiffness[i]
        a, b = edge/pivot, border/pivot
        if factors is not None:
            factors.append((pivot, a, b))
        pivot = shift-diag[i+1]-edge*a
        last -= border*b
        border *= a
    if not (pivot > 0 and last > 0):
        return False
    # The Schur complement and the final original edge now join the same pair.
    edge = border+shift*mass[-2]+stiffness[-2]
    b = edge/pivot
    last -= edge*b
    if factors is not None:
        factors.extend(((pivot, 0., b), (last, 0., 0.)))
    return last > 0


def _residual(mid, upper, diag, mass, stiffness):
    """Positive inverse probe x=(upper M−K)⁻¹1 in scaled coordinates."""
    factors = []
    if not _positive(upper, diag, mass, stiffness, factors):
        raise ValueError("unresolved upper shift")
    n = len(diag)
    x = [1.]*n
    for i, (_, a, b) in enumerate(factors[:-1]):
        x[i+1] += a*x[i]
        x[-1] += b*x[i]
    x[-1] /= factors[-1][0]
    for i in range(n-2, -1, -1):
        pivot, a, b = factors[i]
        x[i] = x[i]/pivot+a*x[i+1]+b*x[-1]
    if not all(v > 0 and math.isfinite(v) for v in x):
        raise ValueError("invalid inverse probe")
    err = left = right = 0.
    for i, v in enumerate(x):
        following = x[(i+1) % n]
        k = diag[i]*v+stiffness[i-1]*x[i-1]+stiffness[i]*following
        m = mid*(v-mass[i-1]*x[i-1]-mass[i]*following)
        err, left, right = max(err, abs(k-m)), max(left, abs(k)), max(right, abs(m))
    return err/(left+right)


def bound(mass, weights):
    """Return lower, upper, bisection iterations and a relative probe residual.

    The residual is ‖Kx−mid Mx‖∞/(‖Kx‖∞+‖mid Mx‖∞) after congruence
    scaling. It is a diagnostic independent of the bisection stopping rule.
    """
    mass, weights = tuple(mass), tuple(weights)
    n = len(mass)
    if (n < 4 or n % 2 or n != len(weights)
            or not all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in mass+weights)):
        raise ValueError("need matching positive finite layers on an even cycle of size >= 4")
    m, ms, me = _normalize(mass)
    w, ws, we = _normalize(weights)
    diag = [(w[i]/m[i])*(3*ws[i]/ms[i]) for i in range(n)]
    scale = max(diag)
    if not 0 < scale < math.inf:
        raise ValueError("unrepresentable pressure scale")
    diag = [x/scale for x in diag]
    me = [.5*x for x in me]
    we = [x*math.sqrt(diag[i])*math.sqrt(diag[(i+1) % n]) for i, x in enumerate(we)]
    # H=max Kᵢᵢ/Mᵢᵢ is attained by a coordinate trial. Elementwise,
    # K ≤ 2 diag(K), M ≥ diag(M)/2 as quadratic forms, hence λ ≤ 4H.
    lo, hi, iterations = 1., 4., 40
    for _ in range(iterations):
        mid = (lo+hi)/2
        if _positive(mid, diag, me, we):
            hi = mid
        else:
            lo = mid
    lo, hi = lo-1e-12, hi+1e-12
    lower, upper = scale*lo, scale*hi
    if not (0 < lower < upper < math.inf and upper-lower <= 1e-10*lower):
        raise ValueError("unrepresentable pressure bracket")
    return dict(lower=lower, upper=upper, iterations=iterations,
                residual=_residual((lo+hi)/2, hi, diag, me, we))
