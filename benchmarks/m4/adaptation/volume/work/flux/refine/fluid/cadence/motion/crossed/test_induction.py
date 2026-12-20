"""Independent operator checks and contamination controls."""
import unittest

import numpy as np

from induction import GRID, N, SITES, compatible, divergences, exact, geometry, measure, near


class Tests(unittest.TestCase):
    def test_refined_cubes_and_grid_mismatch(self):
        previous = None
        for side in (8, 16, 32):
            exact_div, flux = exact(side)
            self.assertEqual(exact_div.shape, (side**3, 3))
            self.assertLess(flux, 1e-14)
            peak = np.max(np.abs(exact_div[:, 0]))
            if previous is not None:
                self.assertGreater(previous/peak, 2.)
            previous = peak
        with self.assertRaisesRegex(ValueError, "wrong resolution"):
            measure(("fixed", "mixed", "live"), b"GRID 16 32 8\n", side=16)
        with self.assertRaisesRegex(ValueError, "gas site count"):
            geometry(SITES, 16)

    def test_refinement_cannot_mix_physical_clocks(self):
        case = ("fixed", "mixed", "off")
        with self.assertRaisesRegex(ValueError, "wrong case"):
            measure(case, b"GRID 8 16 8\nINDUCTION fixed mixed off 0.001953125\n",
                    subdivisions=4)
        with self.assertRaisesRegex(ValueError, "induction clock"):
            measure(case, b"", subdivisions=2)
        for sub in (8, 16):
            for other in (("fixed", "fast", "live"), ("advect", "mixed", "off")):
                with self.assertRaisesRegex(ValueError, "time refinement control"):
                    measure(other, b"", subdivisions=sub)
            with self.assertRaisesRegex(ValueError, "wrong case"):
                measure(case, b"GRID 8 16 8\nINDUCTION fixed mixed off 0.00048828125\n",
                        subdivisions=sub)

    def test_exact_field_has_independent_divergence(self):
        diagnostic, flux = exact()
        self.assertLess(flux, 1e-14)
        self.assertGreater(np.abs(diagnostic).max(axis=0).min(), 1e-3)
        self.assertGreater(np.max(np.abs(diagnostic[:, 2]-diagnostic[:, 1])), 1e-5)

    def test_nonuniform_product_commutes_while_general_data_need_not(self):
        sites = SITES + .01*np.cos(2*np.pi*SITES+[0., 1., 2.])
        width, center = geometry(sites)
        a = np.random.default_rng(20261220).normal(size=GRID+(3,))
        b = compatible(a, width)
        div = divergences(b, width, center)
        self.assertLess(np.abs(div[..., 1]).max(), 1e-12)
        self.assertGreater(np.abs(div[..., 0]).max(), 1e-3)
        self.assertGreater(np.abs(div[..., 2]).max(), 1e-3)
        b[0, 0, 0, 0] += .01
        self.assertGreater(np.abs(divergences(b, width, center)[..., 1]).max(), 1e-3)

    def test_uniform_field_and_owner_order(self):
        width, center = geometry(SITES)
        field = np.zeros(GRID+(3,))+[.25, .75, .125]
        near(divergences(field, width, center), 0., "constant field")
        moved = SITES.copy()
        moved[N, 0] += .001
        with self.assertRaisesRegex(ValueError, "common plane"):
            geometry(moved)

    def test_cancellation_alone_cannot_validate_field(self):
        width, center = geometry(SITES)
        field = np.zeros(GRID+(3,))
        field[0, 0, 0, 1] = 1.
        div = divergences(field, width, center)
        self.assertGreater(np.max(np.abs(div)), 1.)
        near(div.sum(axis=(0, 1, 2)), 0., "periodic sum")


if __name__ == "__main__":
    unittest.main()
