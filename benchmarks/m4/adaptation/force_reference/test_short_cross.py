"""Check the archived contacts against independently integrated shell moments."""
from hashlib import sha256
import json
from math import erf, erfc, exp, isfinite, pi, sqrt
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent


def pinned(name, digest):
    data = (HERE / name).read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"{name} changed")
    return json.loads(data)


def exact():
    # E_s[r], E_s[r²] follow by polynomial integration of the two spline
    # pieces. The Gaussian moments below stop at c, where alpha c = 4.
    c, radius, width = 0.75, 0.028, 3 / 16
    tail = exp(-16) / sqrt(pi)
    missing = erfc(4) + 8 * tail
    first = width * (2 / sqrt(pi) - 34 * tail)
    second = width**2 * (1.5 * erf(4) - 140 * tail)
    i0 = c * missing + first - 31 * radius / 70
    i1 = (c**2 * missing + second - 9 * radius**2 / 40) / 2
    return 1.3 * pi * i0 / 4, -4 * 1.3 * pi * i1 / 3


def check_contacts(rows, reference):
    # The receipts give absolute errors against Simpson's rule, without
    # their signs. Use the triangle inequality for the analytic comparison.
    if len(reference) != 2 or not all(isfinite(x) for x in reference):
        raise ValueError("invalid shell reference")
    a, e = (abs(x - y) for x, y in zip(exact(), reference))
    bounds = {}
    for row in rows:
        if not row.startswith("CONTACT "):
            continue
        _, axes, depth, work, df, de = row.split()
        key = int(axes), int(depth)
        if key in bounds or key[0] not in (1, 2, 3) or key[1] not in (0, 1):
            raise ValueError("unexpected contact")
        if not 0 < int(work) <= 100_000_000:
            raise ValueError("quadrature work")
        f, u = float(df), float(de)
        if not all(isfinite(x) and x >= 0 for x in (f, u)):
            raise ValueError("invalid error")
        bounds[key] = f + (8 >> key[0]) * a, u + e
        if not max(bounds[key]) < 2e-9:
            raise ValueError("contact error")
    if len(bounds) != 6:
        raise ValueError("missing contact")
    return bounds


class ContactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        old = pinned("treepm_short.json", "116c268acd5c5d2571c41263c819571eb09d920d2f41eac790a320b8d4f28983")
        new = pinned("short_cross.json", "f9c81773a4bdbc0a13921e66215242878ea7538675efaa23f9ec8f0584b129da")
        rows = old["repeat"]["ladder"]["records"]
        ref, = (s for s in rows if s.startswith("OCTANT 2 "))
        cls.reference = tuple(map(float, ref.split()[3:5]))
        cls.rows = new["controls"]["records"]

    def test_closed_moments(self):
        bounds = check_contacts(self.rows, self.reference)
        print("SHELL", *exact())
        print("REFERENCE_DIFFERENCE", *(abs(x-y) for x, y in zip(exact(), self.reference)))
        for key in sorted(bounds):
            print("BOUND", *key, *bounds[key])

    def test_missing_and_changed_record(self):
        rows = [s for s in self.rows if not s.startswith("CONTACT 3 1 ")]
        with self.assertRaisesRegex(ValueError, "missing contact"):
            check_contacts(rows, self.reference)
        with self.assertRaisesRegex(ValueError, "contact error"):
            check_contacts(rows + ["CONTACT 3 1 1 1e-4 0"], self.reference)


if __name__ == "__main__":
    unittest.main()
