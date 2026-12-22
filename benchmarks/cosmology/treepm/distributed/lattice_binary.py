"""The lattice.py test pattern as a binary snapshot, for large sizes.

Usage: lattice_binary.py SIDE MESH CUTOFF_WIDTHS THETA OUTPUT.bin
Softening is 1/50 of the particle spacing. This is a timing pattern, not a
cosmological initial condition.
"""
import math
import random
import struct
import sys

import numpy as np

side, mesh = int(sys.argv[1]), int(sys.argv[2])
cutoff, theta, output = float(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
length, omega, hubble, gravity, scale = 50.0, 0.308, 100.0, 43.0187083681447, 0.25
softening = length / side / 50
mass = 3 * omega * hubble**2 / (8 * math.pi * gravity) * length**3 / side**3
random.seed(1)
waves = []
for _ in range(40):
    k = [random.randint(-6, 6) for _ in range(3)]
    phase, size = random.random() * 6.283, random.gauss(0, 1)
    if any(k):
        waves.append((k, phase, 0.05 * size / sum(x * x for x in k)))
q = (np.arange(side) + 0.5) / side
row = np.dtype([("id", "<u8", 2), ("mass", "<f8"), ("x", "<f8", 3), ("q", "<f8", 3)])
with open(output, "xb") as f:
    header = b"openmhd-treepm-1" + struct.pack(
        "<QddQdddddd", side**3, scale, length, mesh, omega, hubble, gravity,
        softening, cutoff, theta)
    f.write(header.ljust(128, b"\0"))
    for z in range(side):
        d = np.zeros((side, side, 3))
        for k, phase, size in waves:
            angle = 2 * np.pi * (k[0] * q[None, :] + k[1] * q[:, None] + k[2] * q[z]) + phase
            d += (size * np.sin(angle))[..., None] * np.array(k)
        place = np.stack(np.broadcast_arrays(q[None, :], q[:, None], q[z]), axis=-1)
        rows = np.zeros(side * side, row)
        rows["id"][:, 0] = 1
        rows["id"][:, 1] = np.arange(side * side) + z * side * side
        rows["mass"] = mass
        rows["x"] = (((place + d) % 1) * length).reshape(-1, 3)
        # Specific canonical momentum q = a v.
        rows["q"] = (scale * 2 * hubble * scale * length * d).reshape(-1, 3)
        f.write(rows.tobytes())
print(f"particles={side**3} softening={softening:.17g} scale={scale}")
