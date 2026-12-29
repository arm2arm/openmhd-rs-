"""Independent manufactured identities for the initial sheet and signed archive rates."""

from hashlib import sha256
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import covariance as c
import review as r


class Covariance(unittest.TestCase):
    def test_uniform(self):
        for velocity, field in ((lambda x: 2., lambda x: 1.+x),
                                (lambda x: 2.+x, lambda x: -3.)):
            rows = [(w, velocity(x), field(x)) for x, w in c.nodes(-0.5, 0.5, 2)]
            force, power, cov = c.moments(rows, 2.)
            self.assertAlmostEqual(force, c.A*field(0.), places=14)
            self.assertAlmostEqual(power, 2*force, places=14)
            self.assertAlmostEqual(cov, 0., places=14)

    def test_affine(self):
        for h in (1., 0.5, 0.125):
            mass, slope = 0.125, -2.
            for boost in (0., 4.):
                rows = [(mass*w/h, boost+3*x, 1.+slope*x) for x, w in c.nodes(-h/2, h/2, 1)]
                force, power, cov = c.moments(rows, boost)
                exact = c.A*mass*3*slope*h*h/12
                self.assertAlmostEqual(cov, exact, places=14)
                self.assertAlmostEqual(power, exact+boost*force, places=14)
                self.assertAlmostEqual(force, c.A*mass, places=14)

    def test_source(self):
        shell = c.radial(4)
        self.assertAlmostEqual(math.fsum(w*(x/c.RADIUS)**2 for x, w in shell), 9/40, places=14)
        cells = c.gas_cells(16, 8)
        self.assertAlmostEqual(math.fsum(m for m, _, _ in cells), c.GAS, places=14)
        self.assertAlmostEqual(math.fsum(m*q for m, q, _ in cells), 0., places=14)
        # Uniform labels have first real mass coefficient -J1(D).
        bessel = math.fsum((-1)**j*(c.D/2)**(2*j+1)/(math.factorial(j)*math.factorial(j+1))
                           for j in range(20))
        kernel, (smooth, gas, dm) = next(c.source_modes(16, cells, 1))
        self.assertTrue(0 < kernel < 1 and gas < 0 and dm < 0)
        self.assertAlmostEqual(smooth/c.MEAN, -bessel, places=13)
        self.assertAlmostEqual(dm/c.DM, -bessel, places=13)
        self.assertNotEqual(gas/c.GAS, dm/c.DM)

    def test_rates(self):
        def sample(dt):
            return dict(dt=dt, rates={k: [1.+dt, -1.+2*dt] for k in r.KEYS})

        intercept = r.extrapolate(sample(0.5), sample(0.125))
        for values in intercept.values():
            self.assertEqual(values, [1., -1.])
        with self.assertRaises(ValueError):
            r.extrapolate(sample(0.5), sample(0.5))

        def profile(f, p, cov, target):
            return dict(force=[f, -f], power=[p, p], covariance=[cov, cov],
                        uniform_force=[target, -target])

        ref = dict(side=2, q=[0.5, -0.5], fields=dict(smooth=profile(2., 1.125, 0.125, 2.),
                   gas_layers=profile(0.5, 0.25, 0., 0.25), dm_points=profile(1., 0.5625, 0.0625, 1.)))
        rates = dict(nominal_force=[1.25, -1.25], paired_force=[2., -2.],
                     nominal_power=[0.625]*2, work=[1.]*2)
        result = r.compare(ref, rates)
        self.assertEqual(result["summary"]["nominal_force_error"]["signed"], 0.)
        self.assertEqual(result["summary"]["nominal_force_error"]["relative_l1"], 0.375)
        self.assertEqual(result["summary"]["paired_force_error"]["relative_l1"], 0.)
        self.assertEqual(result["planes"][0]["mismatch"], 0.375)
        self.assertEqual(result["planes"][0]["target_power"], 0.125)
        self.assertEqual(result["planes"][1]["work_minus_sampled_power"], 0.1875)
        ref["fields"]["gas_layers"]["covariance"][0] += 1e-8
        with self.assertRaisesRegex(ValueError, "power decomposition"):
            r.compare(ref, rates)

    def test_integrity(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "one.visc"
            path.write_bytes(b"one\n")
            digest = sha256(b"one\n").hexdigest()
            self.assertEqual(r.verified(path, digest), b"one\n")
            path.write_bytes(b"one")
            with self.assertRaises(ValueError):
                r.verified(path, digest)
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                r.verified(path, digest)
        change = {k: 0. for k in c.FIELDS}
        data = dict(side=16, modes=c.MODES, source=c.source_digest(), quadrature_change=change,
                    mode_change=change, spline_change=0., mass=[c.GAS/16]*16, q=[0.]*16,
                    slope_bound={s: 0. for s in c.SOURCES},
                    fields={s: {k: [0.]*16 for k in c.FIELDS} for s in c.SOURCES})
        c.limits(data)
        for bad in (dict(modes=512), dict(source="changed"), dict(spline_change=1e-10),
                    dict(mode_change=dict(change, power=1e-10)), dict(mass=[1.]*16),
                    dict(quadrature_change=dict(change, force=math.nan))):
            with self.assertRaises(ValueError):
                c.limits({**data, **bad})


if __name__ == "__main__":
    unittest.main()
