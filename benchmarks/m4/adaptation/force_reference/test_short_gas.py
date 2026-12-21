"""Audit the archived unit-cube image integrals with closed shell moments."""
from math import erf, erfc, exp, isfinite, pi, prod, sqrt
import unittest

from test_short_cross import pinned


def moments():
    # The spline density profile is 2(1−q)³ − 8 max(0, 1/2−q)³.
    # Integrate each part and use a recurrence for the truncated Gaussian.
    c, radius, diameter = 0.75, 0.028, 3 / 16
    tail = exp(-16)
    missing = erfc(4) + 8 * tail / sqrt(pi)
    a = [sqrt(pi) * erf(4) / 2, (1 - tail) / 2]
    for j in range(2, 8):
        a.append(((j - 1) * a[-2] - 4 ** (j - 1) * tail) / 2)
    for k, angle in enumerate([4 * pi, 2 * pi, 8 / 3, 1], 2):
        spline = 384 * (1 - 2 ** (-k - 4)) * radius**k / prod(range(k + 3, k + 7))
        gaussian = 4 * diameter**k * a[k + 2] / sqrt(pi)
        radial = (c**k * missing + gaussian - spline) / k
        yield -1.3 * angle * radial / (k + 1)


def audit(rows):
    a, b, c, d = moments()
    energy = [a - 3*b + 3*c - d, (b - 2*c + d)/2, (c - d)/4, d/8]
    force = [0, -(a - 2*b + c)/2, -(b - c)/4, -c/8]
    errors = {}
    for row in rows:
        if not row.startswith("GAS_IMAGE "):
            continue
        _, level, axes, count, value, _, x, y, z, _ = row.split()
        key = depth, q = int(level), int(axes)
        if key in errors or depth not in (0, 1) or q not in range(4):
            raise ValueError("unexpected image")
        values = list(map(float, [x, y, z, value]))
        expected = [force[q]] * q + [0] * (3 - q) + [energy[q]]
        if not 0 < int(count) <= 5_000_000 or not all(map(isfinite, values)):
            raise ValueError("invalid result")
        delta = [abs(u-v) for u, v in zip(values, expected)]
        if max(delta) >= (2e-6, 2e-8)[depth]:
            raise ValueError("image discrepancy")
        errors[key] = delta[-1], max(delta[:3])
    if len(errors) != 8:
        raise ValueError("missing image")
    return errors


class OverlapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        record = pinned("short_gas.json", "341f10a6ba3b4db5a670f03a8c00694a4b0dba2c7cd46a3781c041735ea39bca")
        cls.rows = record["controls"]["records"]

    def test_closed_moments(self):
        print("OVERLAP", *moments())
        for key, errors in sorted(audit(self.rows).items()):
            print("DIFFERENCE", *key, *errors)

    def test_missing_and_changed_record(self):
        rows = [s for s in self.rows if not s.startswith("GAS_IMAGE 1 1 ")]
        with self.assertRaisesRegex(ValueError, "missing image"):
            audit(rows)
        with self.assertRaisesRegex(ValueError, "image discrepancy"):
            audit(rows + ["GAS_IMAGE 1 1 1 0 0 0 0 0 0"])


if __name__ == "__main__":
    unittest.main()
