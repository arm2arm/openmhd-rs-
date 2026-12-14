"""Independently verify the sampled initial cosmological source in the wave control."""
import unittest

import numpy as np

from mesh import Boxes, Points, coordinate, fourier, slab_work
from sampling import check_initial, potential_error, rates


class SamplingTests(unittest.TestCase):
    def test_exact_lattice(self):
        points = coordinate(8)
        masses = (1+.25*np.cos(2*np.pi*points[:, 0]))/512
        for m in (8, 16):
            pd = fourier(m).potential(Points(points, m).deposit(masses))
            ideal = (-.25/np.pi*np.cos(2*np.pi*coordinate(m)[:, 0])).reshape(pd.shape)
            error = np.linalg.norm(pd-ideal)/np.linalg.norm(ideal)
            for n in (4, 8):
                mode = np.sinc(1/n)*np.sin(2*np.pi*(coordinate(n)[:, 0]+.5/n))
                gas = (1+.12*mode[:, None])/n**3
                live = dict(box=Boxes(n, m, 0.), gas=gas, pd=pd)
                exact = dict(live, pd=ideal)
                for rule in ("spectral", "constant", "linear"):
                    measured = slab_work(live, live, 1., 1/8, rule)[1]
                    analytic = slab_work(exact, exact, 1., 1/8, rule)[1]
                    check_initial(f"drift-{rule}-g{n}p{m}", dict(potential=error, sampled_rate=measured,
                                                                analytic_rate=analytic))

    def test_unsampled_mode_does_not_pass_for_refined_pm(self):
        for n in (4, 8):
            fundamental, alias = rates(n, 16, "linear")
            self.assertGreater(abs(alias), 1e-10)
            row = dict(potential=potential_error(16), sampled_rate=fundamental, analytic_rate=fundamental)
            with self.assertRaisesRegex(ValueError, "sampled_rate"):
                check_initial(f"drift-linear-g{n}p16", row)


if __name__ == "__main__":
    for n in (4, 8):
        for m in (8, 16):
            f, a = rates(n, m, "linear")
            print(n, m, potential_error(m), f, a, f+a, flush=True)
    unittest.main()
