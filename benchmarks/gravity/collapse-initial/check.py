"""Independent continuum comparison for one bounded t=0 Cartesian projection."""

import json
import math
from pathlib import Path
import sys

RADII = (0.125, 0.25, 0.5, 0.75, 1.0, 1.25)
DIRECTIONS = ((1., 0., 0.), (2/7, 3/7, 6/7))


def shell(s):
    if s >= 1:
        return 0.
    x = max(0., 8*s - 7)
    taper = 1 - 10*x**3 + 15*x**4 - 6*x**5
    return 4*math.pi*s*s*taper / math.sqrt(s*s + .0025)


def integrate(f, end, steps):
    h = end / steps
    return h/3 * math.fsum([f(0.), f(end)] + [
        (2 if i % 2 == 0 else 4) * f(i*h) for i in range(1, steps)
    ])


def field(r, eps, steps):
    # Average the Newtonian Plummer kernel over the solid angle analytically.
    # Its potential for a shell of unit mass is -2/(D+ + D-).
    def acceleration(s):
        a = math.hypot(s + r, eps)
        b = math.hypot(s - r, eps)
        return -2 * shell(s) * ((r+s)/a + (r-s)/b) / (a + b)**2
    return integrate(acceleration, 1., steps) / integrate(shell, 1., steps)


def compare(raw, n, eps):
    lines = iter(raw.splitlines())
    tag, count, softening, amplitude, total, ambient = next(lines).split()
    if tag != "sphere" or (int(count), float(softening)) != (n, eps):
        raise ValueError("case identity")
    norm = 1 / integrate(shell, 1., 8192)
    result = dict(total_cloud_mass=float(total), total_ambient_mass=float(ambient),
                  normalization_error=abs(float(amplitude)/norm - 1), radii=[])
    for r in RADII:
        tag, radius, average, point = next(lines).split()
        if tag != "mass" or float(radius) != r:
            raise ValueError("missing mass probe")
        target = integrate(shell, min(1., r), 8192) * norm
        g = field(r, eps, 8192)
        row = dict(radius=r, target=target, cell_average=float(average), centroid=float(point),
                   radial_gravity=g, integration_change=abs(g - field(r, eps, 4096)),
                   probes=[])
        for d, direction in enumerate(DIRECTIONS):
            tag, radius, index, *values = next(lines).split()
            if tag != "force" or (float(radius), int(index)) != (r, d) or len(values) != 6:
                raise ValueError("missing gravity probe")
            cloud = list(map(float, values[:3]))
            ambient = list(map(float, values[3:]))
            expected = [g * x for x in direction]
            full = [x + a for x, a in zip(cloud, ambient)]
            row["probes"].append(dict(
                direction=direction, cloud=cloud, ambient=ambient, full=full,
                relative_error=math.dist(cloud, expected) / abs(g),
                inward=math.fsum(x*y for x,y in zip(full, direction)) < 0))
        result["radii"].append(row)
    if list(lines):
        raise ValueError("unexpected rows")
    rows = result["radii"]
    edge = next(row for row in rows if row["radius"] == 1.)
    result["max_mass_error"] = max(abs(row["target"]-row["cell_average"]) for row in rows)
    result["mass_outside"] = result["total_cloud_mass"] - edge["cell_average"]
    result["max_relative_acceleration_error"] = max(
        p["relative_error"] for row in rows for p in row["probes"])
    checks = dict(
        normalized=result["normalization_error"] < 1e-10,
        quadrature=max(row["integration_change"] for row in rows) < 1e-9,
        cloud_mass=abs(result["total_cloud_mass"]-1.) < 5e-5,
        ambient=abs(result["total_ambient_mass"]-6.4e-5) < 1e-15,
        mass_monotone=all(0 <= a[k] <= b[k] <= result["total_cloud_mass"] + 1e-12
                          for k in ("cell_average", "centroid") for a,b in zip(rows, rows[1:])),
        inward=all(p["inward"] and math.hypot(*p["ambient"]) < 7e-5
                   for row in rows for p in row["probes"]),
    )
    if n == 64:
        checks.update(profile=result["max_mass_error"] < .001,
                      edge=abs(result["mass_outside"]) < .0001,
                      acceleration=result["max_relative_acceleration_error"] < .005)
    result.update(checks=checks, passed=all(checks.values()))
    json.dumps(result, allow_nan=False)
    return result


if __name__ == "__main__":
    report = compare(Path(sys.argv[1]).read_text(), int(sys.argv[2]), float(sys.argv[3]))
    print(json.dumps(report, indent=2, allow_nan=False))
    sys.exit(0 if report["passed"] else 1)
