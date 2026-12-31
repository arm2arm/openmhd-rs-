"""Independent integral test of planar flux freezing in unit comoving coordinates."""
from math import fsum, isfinite, sin, sqrt, tau

EPS = 1.e-3


def cumulative(q):
    return q+EPS*sin(tau*q)/tau


def label(fraction):
    if not 0 <= fraction <= 1:
        raise ValueError("mass fraction")
    if fraction in (0., 1.):
        return fraction
    lo, hi = 0., 1.
    for _ in range(60):
        q = (lo+hi)*.5
        if cumulative(q) < fraction:
            lo = q
        else:
            hi = q
    return (lo+hi)*.5


def compare(width, mass, flux):
    """The last input is the transverse flux in each slab divided by the original mean."""
    n = len(width)
    if not (n == len(mass) == len(flux) and n >= 2
            and all(isfinite(q) and q > 0 for v in (width, mass) for q in v)
            and all(map(isfinite, flux)) and abs(fsum(width)-1.) <= 1.e-12):
        raise ValueError("invalid slab geometry or inventory")
    total = fsum(mass)
    fractions = [fsum(mass[:i])/total for i in range(n+1)]
    labels = [label(s) for s in fractions]
    predicted = [(right-left)/h for left, right, h in zip(labels[:-1], labels[1:], width, strict=True)]
    actual = [f/h for f, h in zip(flux, width, strict=True)]
    error = [x-y for x, y in zip(actual, predicted, strict=True)]
    prefix_error = [fsum(flux[:i])-q for i, q in enumerate(labels)]

    def rms(values):
        return sqrt(fsum(h*q*q for h, q in zip(width, values, strict=True)))

    signal = rms([y-1 for y in predicted])
    return dict(width=width, mass_fraction=fractions, label=labels, predicted=predicted,
                measured=actual, error=error, peak=max(map(abs, error)), rms=rms(error),
                signal=signal, relative_rms=rms(error)/signal if signal > 1.e-14 else None,
                imbalance=fsum(flux)-1, cumulative_peak=max(map(abs, prefix_error)),
                inverse_peak=max(abs(cumulative(q)-s) for q, s in zip(labels, fractions, strict=True)))
