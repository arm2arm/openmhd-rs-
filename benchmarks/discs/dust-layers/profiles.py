"""One-dimensional dust profiles used by the measurement, replay and plot."""

from math import exp, fsum, sqrt
from statistics import geometric_mean

HIGH, STEP = 6.0, 0.1


def rms(mass):
    """Height of a mass profile in bins of width STEP about the midplane."""
    return sqrt(fsum(m * ((i + 0.5) * STEP - HIGH / 2) ** 2 for i, m in enumerate(mass)) / fsum(mass))


def ratio(gas, square):
    """Eq. 12, normalized to the largest exponent to avoid underflow."""
    k = len(gas) // 2
    middle = 0.5 * (gas[k - 1] + gas[k])
    peak = max(gas)
    dust = [m * exp(square * middle * (1 / peak - 1 / m)) if m else 0.0 for m in gas]
    return rms(dust) / rms(gas)


def fit(gas, wanted):
    """ξ² for which Eq. 12 gives the measured ratio of heights."""
    if wanted >= 1:
        return 0.0
    low, high = 1e-6, 1e6
    for _ in range(100):
        middle = sqrt(low * high)
        low, high = (middle, high) if ratio(gas, middle) > wanted else (low, middle)
    return sqrt(low * high)


def resolved(row):
    return row["dust_height"] >= 1.5 * row["cell"]


def common_factor(rows):
    return geometric_mean(row["xi2"] / row["stopping"] for row in rows if resolved(row))
