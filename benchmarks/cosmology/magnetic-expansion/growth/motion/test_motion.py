"""Synthetic checks of the motion reader. Run each method on REANA."""
import math
import unittest
from itertools import product

import motion as m
from test_growth import fixture, stationary


def transverse_reference(centers, widths, n):
    """Direct weighted normal equations and face fluxes for By = cos(2πx)."""
    # Rows are numbered x + n*y + n²*z. Component d must change along edge d.
    cells = [(x, y, z) for z, y, x in product(range(n), repeat=3)]
    center = dict(zip(cells, centers, strict=True))
    size = dict(zip(cells, widths, strict=True))
    field = {p: math.cos(math.tau*x[0]) for p, x in center.items()}

    def neighbor(p, d, side):
        q = list(p)
        q[d] = (q[d]+side) % n
        return tuple(q)

    slopes = {}
    trace = 0.
    for p in cells:
        rows = []
        for d, side in product(range(3), (-1, 1)):
            q = neighbor(p, d, side)
            delta = [math.remainder(a-b, 1.) for a, b in zip(center[q], center[p])]
            if side*delta[d] <= 0 or any(delta[j] for j in range(3) if j != d):
                raise ValueError("neighbor does not follow the specified axis")
            area = math.prod(h for k, h in enumerate(size[p]) if k != d)
            rows.append((area, [1., *delta, field[q]]))
        mat = [[sum(a*r[i]*r[j] for a, r in rows) for j in range(5)] for i in range(4)]
        for col in range(4):
            pivot = max(range(col, 4), key=lambda k: abs(mat[k][col]))
            mat[col], mat[pivot] = mat[pivot], mat[col]
            mat[col] = [v/mat[col][col] for v in mat[col]]
            for k in range(4):
                if k != col:
                    mat[k] = [x-mat[k][col]*y for x, y in zip(mat[k], mat[col])]
        grad = [r[4] for r in mat[1:]]
        trace = max(trace, abs(grad[1])/n)
        values = [field[p]]+[r[4] for _, r in rows]
        alpha = 1.
        for d, side in product(range(3), (-1, 1)):
            dv = grad[d]*size[p][d]*side/2
            if dv:
                edge = max(values) if dv > 0 else min(values)
                alpha = min(alpha, (edge-field[p])/dv)
        slopes[p] = alpha*grad[1]

    def face(p, side):
        q = neighbor(p, 1, side)
        return .5*((field[p]+side*size[p][1]*slopes[p]/2)
                   + (field[q]-side*size[q][1]*slopes[q]/2))

    peak = max(abs(face(p, 1)-face(p, -1))/size[p][1]/n for p in cells)
    return dict(div_ls=trace, div_face=0., div_limited=peak)


def mock(grid="planes"):
    body = []
    for line in stationary().decode().splitlines():
        if line.startswith("EXPANDING_WARM_V1"):
            line = line.replace("EXPANDING_WARM_V1", m.GRIDS[grid])
        body.append(line)
        if line.startswith("STEP "):
            body.append("MOTION "+line.split()[1]+" 0 0 0 0")
        if line.startswith("MODE ") and line.split()[2] == "3":
            x = " ".join(str((k+.5)/8) for k in range(8))
            body.append("PLANES "+line.split()[1]+" "+x+" "+x+" "+x)
    return ("\n".join(body)+"\n").encode()


class Motion(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual([len(m.inventory(k)) for k in ("null", "n8", "n16")], [4, 12, 20])
        for method in m.PROFILES["linear"]:
            self.assertEqual(m.inventory("n16")[method+"-warm-guide-16-64"], (method, "warm-guide", 16, 64))
        with self.assertRaises(ValueError):
            m.history(mock("fixed-linear"), "planes", "warm-zero", 8, 32)

    def test_compact_pair(self):
        linear = m.inventory("n16")
        cases = m.inventory("n16", "compact")
        self.assertEqual(len(cases), 20)
        self.assertTrue(cases.keys().isdisjoint(linear))
        with self.assertRaises(ValueError):
            m.inventory("n8", "unknown")
        for grid, moving in (("fixed-compact", False), ("planes-compact", True)):
            self.assertEqual(cases[grid+"-warm-guide-16-64"], (grid, "warm-guide", 16, 64))
            raw = mock(grid)
            report = m.history(raw, grid, "warm-zero", 8, 32)
            self.assertEqual(any(v["check"] == "missing_motion" for v in report["failures"]), moving)
            with self.assertRaises(ValueError):
                m.history(raw, "planes" if moving else "fixed-linear", "warm-zero", 8, 32)

    def test_product_pair(self):
        cases = m.inventory("n16", "product")
        self.assertEqual(len(cases), 20)
        for profile in ("linear", "compact"):
            self.assertTrue(cases.keys().isdisjoint(m.inventory("n16", profile)))
        for grid, moving in (("fixed-product", False), ("planes-product", True)):
            self.assertEqual(cases[grid+"-warm-zero-8-32"], (grid, "warm-zero", 8, 32))
            raw = mock(grid)
            report = m.history(raw, grid, "warm-zero", 8, 32)
            self.assertEqual(any(v["check"] == "missing_motion" for v in report["failures"]), moving)
            with self.assertRaises(ValueError):
                m.history(raw, "planes-compact" if moving else "fixed-compact", "warm-zero", 8, 32)

    def test_softening_pair(self):
        half = m.inventory("n16", "half")
        self.assertEqual(len(half), 20)
        self.assertTrue(half.keys().isdisjoint(m.inventory("n16", "product")))
        for grid, moving in (("fixed-product-e32", False), ("planes-product-e32", True)):
            self.assertEqual(half[grid+"-warm-guide-16-64"], (grid, "warm-guide", 16, 64))
            raw = mock(grid)
            report = m.history(raw, grid, "warm-zero", 8, 32)
            self.assertEqual(any(v["check"] == "missing_motion" for v in report["failures"]), moving)
            with self.assertRaises(ValueError):
                m.history(raw, grid.removesuffix("-e32"), "warm-zero", 8, 32)

    def test_periodic_planes(self):
        coords = [.98, .23, .42, .69]*3
        centers, widths, peak = m.planes(coords, 4)
        self.assertAlmostEqual(centers[0][0], .97)
        self.assertAlmostEqual(widths[0][1], .27)
        self.assertAlmostEqual(widths[1][0], .22)
        self.assertGreater(peak, .05)
        for bad in ([.98, .23, .23, .69], [.98, .5, .2, .7], [.98, .23, float("nan"), .7]):
            with self.assertRaises(ValueError):
                m.planes(bad*3, 4)

    def test_integrated_modes(self):
        centers, h, _ = m.planes([.08, .32, .51, .77]*3, 4)
        v = list(map(math.prod, h))
        self.assertLess(abs(m.mean_wave(v, centers, h)), 1e-14)
        # Exact integral on the first x slab from the lifted generator midpoints.
        q = m.mean_wave([u if i % 4 == 0 else 0 for i, u in enumerate(v)], centers, h)
        a, b = (.77-1+.08)/2, (.08+.32)/2
        expected = 2*complex(math.sin(math.tau*b)-math.sin(math.tau*a),
                             math.cos(math.tau*a)-math.cos(math.tau*b))/math.tau
        self.assertLess(abs(q-expected), 1e-14)

    def test_divergence(self):
        n = 8
        _, widths, _ = m.planes([(k+.5)/n for k in range(n)]*3, n)
        field = [(math.sin(.6*i), math.cos(.2*i), .25*math.sin(1.1*i)) for i in range(n**3)]
        actual = m.divergences(field, widths, n)
        reference = m.j.divergences(field)
        for key in m.j.DIV:
            self.assertAlmostEqual(actual[key], reference[key], places=13)
        uneven = [.98, .23, .42, .69]
        x, h, _ = m.planes(uneven+[(k+.5)/4 for k in range(4)]*2, 4)
        transverse = [(0., math.cos(math.tau*c[0]), 0.) for c in x]
        self.assertLess(max(m.divergences(transverse, h, 4).values()), 1e-14)
        # With uneven y gaps a curved x profile affects the free intercept
        # and, through it, the fitted y derivative. Arithmetic faces still cancel.
        x, h, _ = m.planes(uneven*3, 4)
        transverse = [(0., math.cos(math.tau*c[0]), 0.) for c in x]
        actual = m.divergences(transverse, h, 4)
        reference = transverse_reference(x, h, 4)
        self.assertGreater(reference["div_ls"], 1e-3)
        self.assertLess(actual["div_face"], 1e-14)
        for key in m.j.DIV:
            self.assertLess(abs(actual[key]-reference[key]), 1e-13, key)

    def test_endpoint_geometry(self):
        row, gas, dm, modes = fixture(m.GUIDE)
        centers, widths, _ = m.planes([(k+.5)/8 for k in range(8)]*3, 8)
        audit = m.j.Audit()
        def recover():
            return m.endpoint(audit, 0, row, gas, dm, 8, m.GUIDE, modes, centers, widths)
        a, b, energy = recover()
        self.assertFalse(audit.failed)
        self.assertAlmostEqual(a.real/modes["gas"][0].real, math.sin(math.pi/8)/(math.pi/8), places=11)
        self.assertLess(abs(b), 1e-14)
        self.assertAlmostEqual(energy, m.GUIDE**2/2)
        gas[20]["x"] += .001
        gas[30]["volume"] *= 1.01
        recover()
        self.assertTrue({"centroid", "volume"} <= {r["check"] for r in audit.failed})

    def test_missing_motion(self):
        report = m.history(mock(), "planes", "warm-zero", 8, 32)
        failed = {r["check"] for r in report["failures"]}
        self.assertEqual(failed, {"missing_motion", "gas_growth", "dm_growth"})
        self.assertFalse(report["passed"])

    def test_velocity_and_residual(self):
        raw = mock().replace(b"MOTION 7 0 0 0 0", b"MOTION 7 1e-8 1e-7 .1 .4")
        report = m.history(raw, "planes", "warm-zero", 8, 32)
        failed = {r["check"] for r in report["failures"] if r["step"] == 7}
        self.assertEqual(failed, {"gcl", "solve", "deformation", "site_drift"})

    def test_framing(self):
        for pattern, change in [(b"MOTION 2 ", b"MOTION 3 "), (b"PLANES 9 ", b"PLANES 9 nan "),
                                (b"MOTION 1 0 ", b"MOTION 1 inf "), (b"END 32", b"END 31")]:
            with self.assertRaises(ValueError):
                m.history(mock().replace(pattern, change), "planes", "warm-zero", 8, 32)


if __name__ == "__main__":
    unittest.main()
