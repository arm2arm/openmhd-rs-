import io
import struct
import unittest

import numpy as np

from advective import GUIDE, auxiliary, cardinal, error, stage, update
from check_advective import read_stage
from origin import BOOSTS


class AdvectiveTests(unittest.TestCase):
    def test_nodes_rotation_and_periodic_images(self):
        points = np.indices((4, 4, 4)).reshape(3, -1).T/4
        field = np.zeros((64, 12))
        field[:, 0] = 2.
        phase = 2.*np.pi*points[:, [1, 2, 0]]
        field[:, 1:4] = 2.*np.sin(phase)
        for shift in (0., .125, -.375):
            x = np.remainder(points + shift, 1.)
            u, jac = auxiliary(x, np.full(64, 1./64), field, np.full(3, shift % 1.))
            # The deposited Fourier mode has eigenvalue 2/3. At nodes its
            # Hermite derivative is the centered two-sided difference.
            expected = np.zeros_like(jac)
            expected[:, [0, 1, 2], [1, 2, 0]] = (8./3.) * np.cos(phase)
            error(u - (2./3.)*np.sin(phase), "nodes")
            error(jac-expected, "derivative direction")
            self.assertGreater(float(np.max(abs(expected-jac.transpose(0, 2, 1)))), 1.)

    def test_between_nodes_and_across_seam(self):
        v, g = cardinal(np.array([1.5, 3.5]))
        error(v - np.array([[-1, 9, 9, -1], [9, -1, -1, 9]])/16., "cubic midpoint")
        error(g - np.array([[.5, -5.5, 5.5, -.5], [5.5, -.5, .5, -5.5]]), "midpoint derivative")

    def test_boosted_constant_and_rejected_terms(self):
        points = np.indices((8, 8, 8)).reshape(3, -1).T/8.
        state = np.zeros((512, 12))
        state[:, 0] = 1.
        state[:, 1:4] = BOOSTS[2]
        state[:, 5:9] = [.1, -.2, .3, -.01]
        volume = np.full(512, 1./512.)
        observed = np.zeros((512, 30))
        observed[:, :3] = BOOSTS[2]

        def check():
            return stage("travelling-2", points, volume, state, (.91, .99, .01), observed)

        result = check()[0]
        self.assertAlmostEqual(result["omit_reference"], max(abs(np.cross(BOOSTS[2], GUIDE))))
        for k in (0, 5, 12, 15, 18, 21, 24):
            observed[0, k] += 1.e-6
            with self.assertRaises(ValueError):
                check()
            observed[0, k] -= 1.e-6
        observed[0, 27] = np.nan
        with self.assertRaises(ValueError):
            check()

    def test_screened_increments_and_corruption(self):
        state = np.zeros((2, 12))
        pred, end = state.copy(), state.copy()
        pred[:, 5:8] = .25*4. + .125
        end[:, 5:8] = .125*(4.-2.) + .5*.125 - .25
        opening, star = ({}, 4., .125), ({}, -2., -.25)
        update(.25, state, pred, end, opening, star)
        with self.assertRaises(ValueError):
            update(.25, state, pred, end, opening, ({}, -2., .25))

    def test_stream_links(self):
        origin = (.125, .5, .875, 1, -2, 3)
        words = " ".join(struct.pack(">d", x).hex() for x in (.25, *origin[:3]))
        text = f"GAUGE 1 STAR 0 2 1 1 -2 3 {words}\nG A" + " 0000000000000000"*30 + "\n"

        def parse(s):
            return read_stage(io.BytesIO(s.encode()), [b"A"], 1, "STAR", (0, 2), .25, origin)

        self.assertEqual(parse(text).shape, (1, 30))
        for a, b in [("G A", "G B"), ("-2", "2"), ("STAR", "OLD"), ("0 2", "0 1"),
                     (words, words[:-1]+"1")]:
            with self.assertRaises(ValueError):
                parse(text.replace(a, b))


if __name__ == "__main__":
    unittest.main()
