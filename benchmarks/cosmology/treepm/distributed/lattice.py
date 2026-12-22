"""Displaced particle lattice for timing and rank-invariance checks.

This is a deterministic test pattern with 40 long waves. It is not a
cosmological initial condition. Usage: lattice.py SIDE OUTPUT.csv
"""
import math
import random
import sys

side, output = int(sys.argv[1]), sys.argv[2]
length, omega, hubble, gravity, scale = 50.0, 0.308, 100.0, 43.0187083681447, 0.25
mass = 3 * omega * hubble**2 / (8 * math.pi * gravity) * length**3 / side**3
random.seed(1)
waves = []
for _ in range(40):
    k = [random.randint(-6, 6) for _ in range(3)]
    phase, size = random.random() * 6.283, random.gauss(0, 1)
    if any(k):
        waves.append((k, phase, 0.05 * size / sum(x * x for x in k)))
with open(output, "x") as f:
    f.write("id,mass,x,y,z,vx,vy,vz\n")
    for i in range(side**3):
        q = [(i // side**d % side + 0.5) / side for d in range(3)]
        d = [0.0] * 3
        for k, phase, size in waves:
            t = size * math.sin(2 * math.pi * sum(a * b for a, b in zip(k, q)) + phase)
            for c in range(3):
                d[c] += k[c] * t
        x = [(a + b) % 1 * length for a, b in zip(q, d)]
        v = [2 * hubble * scale * length * b for b in d]
        f.write(f"{i},{mass:.17e}," + ",".join(f"{y:.17e}" for y in x + v) + "\n")
