"""Check both signs of the initial cross force using the native traces."""
import json
from math import cos, fsum, hypot, pi, sin, tan, tau
import tarfile
import unittest

from archive import DATA
from first import DATA as EARLIER


def amplitudes(n, m, rule):
    """Signed gas fundamental and particle fundamental and third harmonic."""
    x = pi/m
    y = pi/n
    sinc = sin(y)/y
    stencil = sin(2*y)/(2*y)
    if rule == "linear":
        stencil *= 1+sin(y)**2

    def response(q):
        # q=3 is indistinguishable from the fundamental in the gas sine
        # on four cells. The corresponding cosines have opposite sign.
        def node(k, power):
            return x/(tan(k*x)*k**power)
        if rule == "spectral":
            return node(q, 1)+(node(8-q, 1) if m == 16 else 0.)
        potential = node(q, 2)-(node(8-q, 2) if m == 16 else 0.)
        return (stencil if q == 1 else -stencil)*potential

    return response(1), sinc**2*response(1), sinc**2*response(3) if n == 4 else 0.


class ForceTests(unittest.TestCase):
    def check_archive(self, path, count):
        cases = {}
        with tarfile.open(path, "r|xz") as stream:
            for member in stream:
                key, name = member.name.split("/")
                if name == "report.json":
                    cases.setdefault(key, {})["report"] = json.load(stream.extractfile(member))
                elif name == "trace.txt":
                    raw = stream.extractfile(member).read()
                    opening = raw[:raw.index(b"\nSAMPLE 0 1 ")]
                    cases.setdefault(key, {})["opening"] = opening.splitlines()
        self.assertEqual(len(cases), count)
        for key, record in cases.items():
            with self.subTest(key=key):
                opening = record["opening"]
                report = record.get("report")
                _, rule, grid, *_ = key.split("-")
                n, m = map(int, grid[1:].split("p"))
                g, b, c = amplitudes(n, m, rule)
                if report:
                    initial = report["initial"]
                    self.assertAlmostEqual(initial["gas"], abs(1-g), delta=1e-12)
                    self.assertAlmostEqual(initial["particles"], hypot(1-b, c), delta=1e-12)
                # The gas self field is orthogonal to the sine at the initial
                # instant. Project the native acceleration before any kick.
                gas = [line.split() for line in opening if line.startswith(b"GAS ")]
                self.assertEqual(len(gas), n**3)
                mode = fsum(float(r[7])*sin(tau*((int(r[1]) % n)+.5)/n) for r in gas)
                self.assertAlmostEqual(2*mode/n**3, -.5*sin(pi/n)/(pi/n)*g, delta=1e-12)
                points = [line.split() for line in opening if line.startswith(b"PART ")]
                self.assertEqual(len(points), 512)
                for r in points:
                    theta = tau*float(r[3])
                    self.assertAlmostEqual(float(r[9])-float(r[12]),
                                           .24*(b*cos(theta)+c*cos(3*theta)), delta=1e-12)

    def test_first(self):
        # Even the 12 schedule failures have a complete opening force sample.
        self.check_archive(EARLIER/"first.tar.xz", 36)

    def test_second(self):
        count = json.loads((DATA/"checks.json").read_bytes())["cases"]
        self.check_archive(DATA/"waves.tar.xz", count)


if __name__ == "__main__":
    unittest.main()
