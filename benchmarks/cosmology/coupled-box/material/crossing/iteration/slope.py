"""Negative closing-width derivatives of the two γ=5/3 material pressures."""
import math


def parts(mass, drift, opening_heat, h0, h1):
    """Return −∂P*/∂h1 for reversible work and compressive dissipation separately.

    At fixed m, D, I0, h0 put t = (h1/h0)^(1/3). Cancelling t−1 in
    (1−t^−2)/(t³−1) gives (t+1)/(t²(t²+t+1)). Differentiating this
    exact secant, including its continuous limit at t=1, gives

        −P'rev = I0/(3 h1²) t(3t³+6t²+4t+2)/(t²+t+1)².

    Evaluate the polynomial ratio in t or its reciprocal, whichever is
    at most one. No power-series truncation or width cutoff is needed.
    """
    values = (mass, drift, opening_heat, h0, h1)
    try:
        if not all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in values):
            raise ValueError("expected finite positive mass, drift, opening heat and widths")
        dissipative = 0.
        if h1 < h0:
            t = (h1/h0)**(1/3)
            numerator = t*(2+t*(4+t*(6+3*t)))
            # P_diss = 4m (h0−h1)² / [D² (h0+h1) (1+t²)].
            # Factor out one width difference before taking the limit.
            compression = (h0-h1)/h0
            z = compression/(1+h1/h0)
            factor = 2+z+2*compression/(3*t*(1+t*t))
            dissipative = (mass/drift)*(4*z*factor/(1+t*t))/drift
        else:
            t = (h0/h1)**(1/3)  # reciprocal
            numerator = 3+t*(6+t*(4+2*t))
        reversible = (opening_heat/h1)*(numerator/(3*(1+t+t*t)**2))/h1
    except ArithmeticError as exc:
        raise ValueError("unrepresentable pressure slope") from exc
    if not (math.isfinite(reversible) and reversible > 0 and math.isfinite(dissipative)
            and (h1 >= h0 or dissipative > 0)):
        raise ValueError("unrepresentable pressure slope")
    return reversible, dissipative
