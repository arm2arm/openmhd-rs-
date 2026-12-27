"""Small independent checks before releasing the nonlinear cases."""
import gzip
from hashlib import sha256
import math
from pathlib import Path
import tempfile
import unittest

import onset as o


class Onset(unittest.TestCase):
    def test_seed_stresses(self):
        for gamma in (2., 5/3):
            for mode in o.MODES:
                state = o.reconstruct(o.seed(32, gamma, mode), gamma, 0, 32)
                c = 1.05*math.pi*o.G
                energy = 0 if mode == "axis" else (0.02*c)**2/2
                self.assertAlmostEqual(state["pressure"], c*c/gamma, places=12)
                self.assertAlmostEqual(state["kinetic"], energy+(0.01/math.pi)**2/4, places=12)
                self.assertAlmostEqual(state["reynolds"], energy*(3/10+6/37), places=12)
                self.assertAlmostEqual(state["variance"], 0.00005, places=12)
                self.assertEqual(state["variance_y"], 0.)
                self.assertAlmostEqual(state["potential"], -o.G*0.0001, places=12)
                self.assertAlmostEqual(state["gravity"], 0., places=12)
        with self.assertRaises(ValueError):
            o.reconstruct(o.seed(16, 2., "phase"), 2., 0.25, 16)

    def test_swung_fourier_mode(self):
        n = 16
        rho = [1+0.125*math.cos(math.tau*(j-3*i)/n) for j in range(n) for i in range(n)]
        for phase in (0, 3, 5, 11, 12):
            mx = (phase-3+8) % 16-8
            norm = math.hypot(mx, 1)
            e, g = o.gravity(rho, n, phase)
            expected = -math.pi*o.G*0.125**2/2/(math.tau*norm/o.L)
            self.assertAlmostEqual(e, expected, places=13)
            self.assertAlmostEqual(g, -expected*mx/norm**2 if abs(mx) < 8 else 0., places=13)

    def test_row_guards(self):
        state = dict.fromkeys(o.COLUMNS, 0.)
        state.update(o.reconstruct(o.seed(16, 2., "lead"), 2., 0., 16))

        def line(**extra):
            row = {**state, **extra}
            return "ROW " + " ".join(str(row[k]) for k in o.COLUMNS)

        first = o.record(line(), 0, 2., None)
        valid = dict(t=1/16, steps=16, cooled=1e-4, blend_work=-0.0625, blend_peak=1.)
        o.record(line(**valid), 1, 2., first)
        for change in (dict(t=0.), dict(steps=1), dict(mean_b=1e-20), dict(p_min=0.),
                       dict(variance_y=1.), dict(gravity_balance=1e-5), dict(blend_peak=0.5),
                       dict(alpha=0.), dict(cooled=0.), dict(q=math.nan)):
            with self.assertRaises(ValueError):
                o.record(line(**{**valid, **change}), 1, 2., first)

    def test_window_and_screen(self):
        # A laminar equilibrium passes energy balance with no gravitational transport.
        rows = [dict(t=i/16, pressure=0.045, q=0.5, alpha=1/90, reynolds=0., gravity=0.,
                     viscous=0.0015, magnetic=0., maxwell=0., kinetic=0., potential=0.,
                     cooled=0.00225*i/16, variance=0., variance_y=0., blend_work=0.)
                for i in range(97)]
        control = o.window(rows, 2.)
        self.assertTrue(control["passed"])
        self.assertFalse(o.screen(control, control)["passed"])
        self.assertIsNone(control["fraction_y"])
        case = dict(control, fraction_y=0.11, transport=0.002, gravity=0.003)
        self.assertTrue(o.screen(case, control)["passed"])
        for change in (dict(gravity=0.), dict(transport=0.0015), dict(fraction_y=0.10)):
            self.assertFalse(o.screen({**case, **change}, control)["passed"])
        self.assertFalse(o.screen(case, case)["passed"])
        rows[-1]["kinetic"] = 0.01
        self.assertFalse(o.window(rows, 2.)["passed"])

    def test_receipt_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            data = b"example\n"
            compressed = gzip.compress(data, mtime=0)
            (d/"k.txt.gz").write_bytes(compressed)
            job = dict(inputs={"solver": "bin"}, args="timeout 1800 ./solver g2 lead 6".split(),
                       return_code=0, cpu=1, threads=1, memory="2Gi", compression="gzip",
                       trailing_lfs_removed=0, archived_sha256=sha256(compressed).hexdigest(),
                       output_sha256=sha256(data).hexdigest())

            def read(**change):
                return o.packet(d, "k", {**job, **change}, "bin", "g2", "lead", 6)

            self.assertEqual(read(), data)
            for change in (dict(threads=2), dict(trailing_lfs_removed=1), dict(output_sha256="x"),
                           dict(archived_sha256="x"), dict(args=job["args"][:-1]), dict(return_code=1)):
                with self.assertRaises(ValueError):
                    read(**change)


if __name__ == "__main__":
    unittest.main()
