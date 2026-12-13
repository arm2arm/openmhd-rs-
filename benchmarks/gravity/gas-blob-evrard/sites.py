from math import cos, sin, sqrt, pi
from random import Random
from pathlib import Path

rng = Random(20261211)
cloud = []
for i in range(68):
    radius = sqrt(((29 * i) % 68 + rng.uniform(.25, .75)) / 68)
    z = 1 - 2 * (i + rng.uniform(.25, .75)) / 68
    azimuth = i * pi * (3 - sqrt(5)) + rng.uniform(-.15, .15)
    cloud.append((radius * sqrt(1-z*z) * cos(azimuth),
                  radius * sqrt(1-z*z) * sin(azimuth), radius * z))

def distance(a, b):
    return sum((d - 4 * round(d / 4))**2 for d in (x-y for x, y in zip(a, b)))

candidates = [tuple(rng.uniform(-2, 2) for _ in range(3)) for _ in range(4096)]
candidates = [a for a in candidates if sum(x*x for x in a) > 1.12**2]
cost = [min(distance(a, b) for b in cloud) for a in candidates]
for _ in range(32):
    j = max(range(len(candidates)), key=cost.__getitem__)
    cloud.append(candidates[j])
    cost = [min(d, distance(a, cloud[-1])) for a, d in zip(candidates, cost)]
Path(__file__).with_name("sites.txt").write_text(
    "".join(" ".join(format(x + 2, ".17g") for x in a) + "\n" for a in cloud))
