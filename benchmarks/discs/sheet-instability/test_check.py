"""Synthetic and analytic controls for check.py. No solver evidence is generated."""
import contextlib
import io
import math
from pathlib import Path
import tempfile
import unittest

import check


class SheetChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def history(self, name, n, variant="standard"):
        lines = [f"RUN {name} {n} {variant}", "COLUMNS " + " ".join(check.COLUMNS)]
        for i, ref in enumerate(check.reference(name)):
            row = dict.fromkeys(check.COLUMNS, 0)
            row.update(t=i/4, steps=i*n*(2 if variant == "half" else 1), rho_min=1., p_min=0.6)
            row.update(zip(check.COEFFICIENTS, ref))
            # Deliberately give the synthetic histories a second-order error.
            if i:
                row["pc"] += 1/n**2
            lines.append("ROW " + " ".join(str(row[k]) for k in check.COLUMNS))
        lines.append("COMPLETE " + "f"*64)
        path = self.folder / f"{name}-{n}-{variant}.txt"
        path.write_text("\n".join(lines))
        return path

    def test_amplitudes_and_unwrapped_frequency(self):
        for name, q in check.TOOMRE.items():
            path = self.history(name, 32)
            rows, _ = check.read(path, name, 32, "standard")
            self.assertAlmostEqual(check.rate(rows, q < 1), check.theory(name), places=11)
            if q > 1:
                # The final phase alone aliases by at least one full turn.
                self.assertGreater(check.theory(name) * rows[-1]["t"], 2 * math.pi)
                rows[1].update(dc=-1., ds=0.)
                with self.assertRaises(ValueError):
                    check.rate(rows, False)

    def test_leading_wave_invariants(self):
        for i, row in enumerate(check.reference("swing")):
            d, u, v = row[0], row[3], row[5]
            k = -2 + 1.5 * i / 4
            # Potential vorticity conservation with k_y = 1.
            self.assertAlmostEqual(k*v - u - d/2, -0.5, places=9)
            self.assertEqual(row[8:], (0., 0., 0., 0.))
        magnetic = check.reference("magnetic")
        self.assertNotEqual(magnetic[-1][8], 0.)
        self.assertNotEqual(magnetic[-1][0], check.reference("swing")[-1][0])
        for i, row in enumerate(magnetic):
            self.assertAlmostEqual((-2 + 1.5 * i / 4) * row[8] + row[10], 0., places=9)
        self.assertAlmostEqual(check.rhs(0, (1., 0.5, -0.25, 0., 0.), True)[3], 0.1875)

    def test_malformed_histories(self):
        path = self.history("grow800", 16)
        lines = path.read_text().splitlines()
        for bad in (lines[:-1], lines[:2] + lines[3:], lines[:3] + lines[2:],
                    lines[:3] + lines[2:3] + lines[4:]):
            path.write_text("\n".join(bad))
            with self.assertRaises(ValueError):
                check.read(path, "grow800", 16, "standard")
        for i, word, replacement in ((0, 1, "grow625"), (1, 2, "wrong"), (2, 3, "0.9"),
                                     (3, 5, "nan"), (4, 2, "2"), (5, 15, "-1"), (-1, 1, "bad")):
            bad = lines.copy()
            fields = bad[i].split()
            fields[word] = replacement
            bad[i] = " ".join(fields)
            path.write_text("\n".join(bad))
            with self.assertRaises(ValueError):
                check.read(path, "grow800", 16, "standard")

    def test_physical_bounds(self):
        path = self.history("grow625", 32)
        rows, _ = check.read(path, "grow625", 32, "standard")
        self.assertTrue(check.limits(rows))
        for field in check.BUDGET + ["gravity_balance", "net_gravity", "centred", "mean_error",
                                     "rho_min", "p_min"]:
            bad = rows.copy()
            bad[2] = dict(rows[2])
            bad[2][field] = 0. if field.endswith("_min") else 1e-8
            self.assertFalse(check.limits(bad), field)
        self.assertTrue(check.convergence([.04, .01, .0025])[1])
        for errors in ([.04, .01, 0.], [.04, .03, .02], [.8, .2, .05], [.04, .04, .001]):
            self.assertFalse(check.convergence(errors)[1])

    def test_full_ladders_and_restart(self):
        for axis, count in ((True, 14), (False, 7)):
            plan = list(check.cases(axis))
            self.assertEqual(len(set(plan)), count)
            for key in plan:
                self.history(*key)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(check.compare(self.folder, axis))
        path = self.folder / "magnetic-32-restart.txt"
        path.write_text(path.read_text().replace("f"*64, "0"*64))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(check.compare(self.folder, False))
        path = self.folder / "grow800-32-boost.txt"
        lines = path.read_text().splitlines()
        cells = lines[-2].split()
        cells[3] = str(float(cells[3]) * 1.001)
        lines[-2] = " ".join(cells)
        path.write_text("\n".join(lines))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(check.compare(self.folder, True))


if __name__ == "__main__":
    unittest.main()
