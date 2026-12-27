"""Synthetic controls for isolated gravity, kick work and magnetic traction."""
from hashlib import sha256
from io import BytesIO
import math
from types import SimpleNamespace
import unittest

import isolated as iso
from check_surface import Cell, GUIDE, ZERO


class Isolated(unittest.TestCase):
    def test_isolated_kernel(self):
        h = iso.RADIUS
        self.assertEqual(iso.spline(0.)[0], -16.)
        for r, phi, enclosed in ((h/2, -28/(15*h), 19/30), (h, -1/h, 1.), (1., -1., 1.)):
            p, factor = iso.spline(r)
            self.assertAlmostEqual(p, phi, places=12)
            self.assertAlmostEqual(factor*r**3, enclosed, places=13)
        for r in (.2*h, .74*h, 1.06*h):
            step = 1e-6
            derivative = (iso.spline(r+step)[0]-iso.spline(r-step)[0])/(2*step)
            self.assertAlmostEqual(derivative, r*iso.spline(r)[1], delta=2e-7)

    def test_isolated_forces(self):
        direct = iso.Direct(8)
        mass = [0.]*512
        mass[0], mass[7] = 2., 3.
        # These are adjacent across the gas seam but 7/8 apart for gravity.
        p, g = direct.at(0, mass)
        self.assertAlmostEqual(p, -3*8/7.)
        self.assertAlmostEqual(g[0], 3*(8/7)**2)
        self.assertEqual(g[1:], (0., 0.))
        q, a = direct.at(7, mass)
        self.assertAlmostEqual(a[0]*3+g[0]*2, 0.)
        self.assertAlmostEqual((2*p+3*q)/2, -6*8/7.)
        self.assertEqual(len(set(direct.probes)), 10)
        self.assertGreater(direct.uniform_max(8), 0.)
        # Exercise negative displacements and a carry across both index strides.
        mass = [0.]*512
        mass[64] = 1.
        p, g = direct.at(63, mass)
        d = (-7/8, -7/8, 1/8)
        self.assertAlmostEqual(p, -1/math.hypot(*d))
        for x, y in zip(g, d):
            self.assertAlmostEqual(x, y/math.hypot(*d)**3)

    def test_isolated_wire(self):
        grid = SimpleNamespace(n=2, steps=32, dt=1/256)
        header = "ISOLATED_V1 face guide plus 2 32 0.00390625 0.0625\n"
        body = "FRAME 0 0 -2 28 28 0\n"+"".join(f"W {i} -4 0 0 0\n" for i in range(8))
        def parse(native):
            reader = iso.Native(BytesIO(native.encode("ascii")))
            iso.work_header(reader, "face", "guide", "plus", grid)
            result = iso.work_frame(reader, 0, grid)
            self.assertEqual(reader.digest.hexdigest(), sha256(native.encode("ascii")).hexdigest())
            return result
        text = header+body
        self.assertEqual(parse(text).phi, (-4.,)*8)
        for a, b in (("face", "kinetic"), ("0.0625", "0.125"), ("28 28", "27 28"),
                     ("28 0\n", "28 1\n"), ("W 1", "W 2"), ("-4 0", "nan 0"),
                     ("-4 0", "-4 1"), ("\n", "\r\n")):
            with self.subTest(a=a), self.assertRaises(ValueError):
                parse(text.replace(a, b, 1))
        for args in (("face", "guide", "plus", 32), ("kinetic", "off", "minus", 8),
                     ("face", "zero", "wrong", 16), ("blend", "guide", "plus", 8)):
            with self.assertRaises(ValueError):
                iso.experiment(*args)

    def test_isolated_work(self):
        grid = SimpleNamespace(dt=1/8, volume=1., faces=[(0, 1, -1, 0, 0)])
        before = [Cell((1., 0., 0., 0., 1.), ZERO, (2., 0., 0.)),
                  Cell((2., 0., 0., 0., 1.), ZERO, (-1., 0., 0.))]
        norms = [iso.surface.scales(c.q) for c in before]
        faces = {(0, 1): ((.25, 0., 0., 0., 0.), .75, .5)}
        prev = iso.Work(-2., (-2., -1.), (0.,)*2, (0.,)*2, (0.,)*2)
        op = (1/128, 1/256)
        for rule in ("kinetic", "face"):
            cl = (0., 0.) if rule == "kinetic" else (-.125-op[0], -.125-op[1])
            work = iso.Work(-1.75, (-1.75, -.75), op, cl, (-.125, -.125))
            after = [Cell((.75, .125, 0., 0., 1+op[0]+cl[0]), ZERO, ZERO),
                     Cell((2.25, -.125, 0., 0., 1+op[1]+cl[1]), ZERO, ZERO)]
            _, row = iso.sources(rule, grid, before, after, prev, work, faces, norms)
            self.assertEqual(row["max_cell_step_residual"], 0.)
            self.assertEqual(row["max_local_work_error"], 0.)
            self.assertEqual(row["face_work"], -.25)
            self.assertEqual(row["seam_work"], -.25)
            damaged = work._replace(closing=(cl[0]+.1, cl[1]-.1))
            _, bad = iso.sources(rule, grid, before, after, prev, damaged, faces, norms)
            self.assertGreater(bad["max_local_work_error"], .09)

    def test_isolated_maxwell(self):
        grid = iso.experiment("face", "guide", "plus", 8)
        constant = [Cell((), (0., 0., GUIDE), ZERO)]*512
        # An antisymmetric linear twist on the two caps, with no Bz perturbation.
        twist = [Cell((), (y*z*grid.dt, -x*z*grid.dt, GUIDE), ZERO) for x, y, z in grid.arms]
        torque = iso.maxwell(constant, twist, grid, 1, True)
        self.assertEqual(torque["initial"], 0.)
        self.assertAlmostEqual(torque["slope"], -1/65536, places=14)
        self.assertAlmostEqual(torque["analytic"], -53/1866240, places=16)
        self.assertAlmostEqual(torque["midpoint"], -5/221184, places=16)
        self.assertEqual(iso.parity(twist, grid, True)["max_midplane_error"], 0.)
        self.assertGreater(iso.maxwell(constant, constant, grid, -1, True)["analytic"], 0.)
        empty = [Cell((), ZERO, ZERO)]*512
        self.assertEqual(iso.maxwell(empty, empty, grid, -1, False)["slope"], 0.)

    def test_isolated_thermal(self):
        # Unit density and pressure, arbitrary translation and harmonic field.
        cell = Cell((1., 2., 0., 0., 2.+1.5+GUIDE**2/2), (0., 0., GUIDE), ZERO)
        values = iso.thermal([cell], 1.)
        self.assertAlmostEqual(values["entropy"], 0.)
        self.assertAlmostEqual(values["min_k"], 1.)
        with self.assertRaises(ValueError):
            iso.thermal([cell._replace(q=(1., 2., 0., 0., 2.))], 1.)

    def test_isolated_budget(self):
        start = dict(total=(1., 0., 0., 0., 2.), u=-1.)
        row = dict(total=(1., 0., 0., 0., 2.25), u=-1.125, opening=.125, closing=.125,
                   face_work=.125, kinetic_work=.25, seam_work=.125, max_local_work_error=0.)
        bad = iso.accounting(start, [row])
        self.assertEqual(bad["last_defect"], .125)
        self.assertFalse(iso.energy_failures("kinetic", bad))
        self.assertIn("energy.max_abs_defect", iso.energy_failures("face", bad))
        good = iso.accounting(start, [dict(row, total=(1., 0., 0., 0., 2.125), closing=0.)])
        self.assertFalse(iso.energy_failures("face", good))
        bad["max_face_identity_error"] = 1e-10
        self.assertIn("energy.max_face_identity_error", iso.energy_failures("kinetic", bad))


if __name__ == "__main__":
    unittest.main()
