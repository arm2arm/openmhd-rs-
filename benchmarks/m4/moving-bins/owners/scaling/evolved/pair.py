"""Pair all five synchronized snapshots, returning fields to the rest frame."""
import numpy as np

from boxes import BOOST
from replay import END, check, require


def rest_frame(row, index, boosted):
    density = row[..., 8:9]/row[..., 7:8]
    velocity = row[..., 9:12]/row[..., 8:9]
    energy = row[..., 12:13]/row[..., 7:8]
    shift = np.zeros(3)
    if boosted:
        shift = BOOST*(index*END/4)
        energy = energy-density*np.sum((velocity-BOOST/2)*BOOST, axis=-1, keepdims=True)
        velocity = velocity-BOOST
    return dict(generator=row[..., 1:4]-shift, centroid=row[..., 4:7]-shift,
                volume=row[..., 7:8], density=density, momentum=density*velocity,
                velocity=velocity, energy=energy, pressure=row[..., 13:14],
                magnetic=row[..., 14:17])


def compare(a, b, n, *, kind):
    require(kind in ("boost", "release", "timesteps"), "comparison")
    expected = (5, n**3, 26)
    require(a.shape == b.shape == expected, "snapshot shapes")
    require(np.array_equal(a[..., 0], b[..., 0]) and
            np.array_equal(a[0, :, 0], np.arange(n**3)), "cell identity")
    peak, rms = {}, []
    for index, (first, second) in enumerate(zip(a, b, strict=True)):
        ref = rest_frame(first, index, False)
        sample = rest_frame(second, index, kind == "boost")
        for key in ref:
            delta = ref[key]-sample[key]
            if key == "volume":
                delta = delta/ref[key]
            bound = 1e-10 if key in ("volume", "centroid", "generator") else 1e-8
            if kind == "timesteps" and key not in ("volume", "centroid", "generator"):
                bound = np.inf  # Temporal differences are measured, without a new tolerance.
            require(np.isfinite(delta).all(), "nonfinite difference")
            peak[key] = max(peak.get(key, 0.), check(delta, bound, kind+" "+key))
        rms.append(float(np.sqrt(np.sum((ref["magnetic"]-sample["magnetic"])**2*ref["volume"]))))
    return dict(peak=peak, field_rms=rms)
