#!/usr/bin/env python3
"""Grid-scale share of the added potential of EQUAL_FIELD.md. Needs NumPy.

usage: spectrum.py PART-FILE...

The files are written by `moving-wave-ladder gauge-series` with the rule
1e-3:FILE. The cells are taken as a regular lattice, although they are
displaced by up to 0.15 widths, so the shares are estimates.
"""

import hashlib
import sys

import numpy as np

for name in sys.argv[1:]:
    words = np.fromfile(name, "<f8")
    n = round(((len(words) - 1) / 3) ** (1 / 3))
    part = words[1:].reshape(n, n, n, 3)
    power = (abs(np.fft.fftn(part, axes=(0, 1, 2)) / n**3) ** 2).sum(-1)
    k = np.fft.fftfreq(n, 1 / n) ** 2
    size = np.sqrt(k[:, None, None] + k[:, None] + k)
    share = np.sqrt(power[size >= n / 4].sum() / power.sum())
    digest = hashlib.sha256(words.tobytes()).hexdigest()[:16]
    print(f"{n}³  {share:.3f} of the RMS at |k| >= N/4  {digest}")
