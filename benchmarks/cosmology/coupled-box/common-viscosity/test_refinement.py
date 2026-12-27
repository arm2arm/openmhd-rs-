"""Synthetic refinement controls. No archive or external modules are needed."""

from hashlib import sha256
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import check_common as c
import refinement as r


def history(count, stop):
    """Minimal zero-valued records for the clock and continuity parser only."""
    lines = [f"C2_COMMON_VISCOSITY_V1 linear scaled 16 {count} {c.K0}"]
    for j in range(1, stop+1):
        lines.append(f"STEP {j} " + " ".join(map(str, c.factors(j, count))))
        for tag in "START FIELD0 OPEN FLUX BEFORE AFTER SCALE PLANE RIGHT FIELD1 KICK FINAL".split():
            if tag == "SCALE":
                lines.append("SCALE 0 0")
            else:
                size = {"FIELD0": 8, "FIELD1": 8, "PLANE": 10, "RIGHT": 4}.get(tag, 5)
                lines.extend(f"{tag} {i}" + " 0"*size for i in range(16))
        lines.append(f"DONE {j}")
    return "\n".join(lines + [f"END {stop}"])


class Refinement(unittest.TestCase):
    def test_epochs(self):
        self.assertEqual(len(r.CASES), 24)
        self.assertEqual(len(r.SHARED), 8)
        for count, stop in ((192, 1), (384, 2), (768, 4), (1536, 8)):
            text = history(count, stop)
            steps = c.parse(text, "linear", "scaled", 16, count, stop=stop)
            self.assertEqual(len(steps), stop)
            self.assertEqual(steps[-1]["STEP"][1], r.END)
            if count <= 384:
                self.assertEqual(steps, c.parse(text, "linear", "scaled", 16, count))
            with self.assertRaises(ValueError):
                c.parse(text, "linear", "scaled", 16, count, stop=stop+1)
        for old, new in (("STEP 8 ", "STEP 9 "), ("DONE 7", "DONE 8"),
                         ("END 8", "END 4"), ("FIELD1 4 0 ", "FIELD1 4 1 ")):
            with self.assertRaises(ValueError):
                c.parse(text.replace(old, new, 1), "linear", "scaled", 16, 1536, stop=8)
        self.assertEqual(c.STOPS, {192: 1, 384: 2})

    def test_seed(self):
        for n in r.SIDES:
            gas, dm, _ = r.smooth(n)
            self.assertAlmostEqual(math.fsum(u[0] for u in gas), r.GAS, places=14)
            self.assertAlmostEqual(math.fsum(u[1] for u in gas), 0., places=14)
            self.assertAlmostEqual(math.fsum(u[1] for u in gas[:n//2]),
                                   r.GAS * r.D / math.tau**2, places=14)
            self.assertEqual(dm[0][1:], (0., 0.))
            self.assertEqual(dm[n//2][1:], (0.5, 0.))
            self.assertAlmostEqual(dm[n//4][1], 0.25 + r.D/math.tau)
            self.assertAlmostEqual(dm[n//4][2], r.D/(2*math.tau))
            for u in gas:
                self.assertAlmostEqual(c.primitives(u, n)[3]/c.K0, 1., places=12)
            field = [(0., 0., 0., *row, 0., 0.) for row in dm]
            first = dict(START=gas, FIELD0=field)
            r.seed(first, gas, dm)
            for tag, j in (("START", 0), ("START", 1), ("START", 4),
                           ("FIELD0", 3), ("FIELD0", 4), ("FIELD0", 5)):
                rows = list(first[tag])
                row = list(rows[-1])
                row[j] += 1e-8
                rows[-1] = tuple(row)
                with self.assertRaises(ValueError):
                    r.seed({**first, tag: rows}, gas, dm)

    def test_projection(self):
        # The exact sinusoidal kinetic integral is independent of the mesh.
        # The smooth internal integral is independent of the partition too.
        total_internal = []
        for n in r.SIDES:
            gas, _, excess = r.smooth(n)
            kinetic = math.fsum(u[1]**2/(2*u[0]) for u in gas)
            exact = r.GAS*(r.D/(2*math.tau))**2/4
            self.assertAlmostEqual((kinetic+excess["variance"])/exact, 1., places=12)
            self.assertGreater(excess["variance"], 0.)
            self.assertGreater(excess["convexity"], 0.)
            self.assertEqual(excess["smooth_excess"], excess["variance"]+excess["convexity"])
            total_internal.append(math.fsum(map(c.thermal, gas))+excess["convexity"])
        self.assertLess(max(total_internal)/min(total_internal)-1, 1e-10)

    def test_ladders(self):
        def series(offsets, sides=r.SIDES, physical=True):
            rows = {r.key("linear", n, count): dict(fraction_thermal=1/m+x, physical_pass=physical)
                    for n, m in zip(r.SIDES, sides) for count, x in zip(r.CLOCKS, offsets)}
            return r.ladders(rows, "linear")

        good = (1., 0.5, 0.75, 0.625)
        result = series(good, physical=False)
        self.assertTrue(result["convergence_pass"])
        self.assertFalse(result["physical_pass"])
        mesh_tie = series(good, (16, 16, 64))
        self.assertTrue(mesh_tie["clock_pass"])
        self.assertFalse(mesh_tie["mesh_pass"])
        for offsets in ((1., 0.5, 1., 0.75), (1., 0.5, 0.25, 0.)):
            clock_tie = series(offsets)
            self.assertFalse(clock_tie["clock_pass"])
            self.assertTrue(clock_tie["mesh_pass"])
            self.assertTrue(clock_tie["physical_pass"])
        with self.assertRaises(ValueError):
            r.decreasing([1., math.nan, 0.])

    def test_restriction(self):
        # Fine planes have cancelling momenta. Restricting pressure before
        # subtracting the resolved kinetic energy would give the wrong answer.
        fine = [(0.25, 0.125, 0., 0., 0.25), (0.25, -0.125, 0., 0., 0.25)] * 2
        coarse = [(0.5, 0., 0., 0., 0.5)] * 2
        self.assertNotEqual(c.primitives(fine[0], 4)[2], c.primitives(coarse[0], 2)[2])
        base = dict(a=r.END, fraction_thermal=0.5, excess_fraction=0., max_dq=0.,
                    minimum_k=1., central_k=1., thermal_ratio=1., variance_fraction=0.25,
                    convexity_fraction=0.125, smooth_excess_fraction=0.375,
                    heat_minus_smooth_fraction=0.125, heat_over_smooth_excess=4/3)
        new = dict(base, fraction_thermal=0.25, variance_fraction=0.0625,
                   smooth_excess_fraction=0.1875, heat_minus_smooth_fraction=0.0625)
        delta = r.difference((base, coarse), (new, fine))
        self.assertEqual(max(delta["profile_max_abs"].values()), 0.)
        self.assertEqual(delta["heat_minus_smooth_fraction"],
                         delta["fraction_thermal"]-delta["variance_fraction"]-delta["convexity_fraction"])
        with self.assertRaises(ValueError):
            r.difference((base, coarse), (dict(new, a=0.25), fine))

    def test_overlap(self):
        with TemporaryDirectory() as folder:
            here = Path(folder)
            old = here / "old"
            old.mkdir()
            pins = {}
            for ext, key in (("csv", "csv_sha256"), ("visc", "ledger_sha256")):
                data = f"example {ext}\n".encode()
                pins[key] = sha256(data).hexdigest()
                for path in (here, old):
                    (path / f"case.{ext}").write_bytes(data)
            r.identical(here, old, "case", pins)
            for ext in ("csv", "visc"):
                path = here / f"case.{ext}"
                original = path.read_bytes()
                path.write_bytes(original.replace(b"\n", b"\r\n"))
                with self.assertRaises(ValueError):
                    r.identical(here, old, "case", pins)
                path.write_bytes(original)
            for path in (here, old):
                (path / "case.csv").write_bytes(b"same corruption")
            with self.assertRaises(ValueError):
                r.identical(here, old, "case", pins)


if __name__ == "__main__":
    unittest.main()
