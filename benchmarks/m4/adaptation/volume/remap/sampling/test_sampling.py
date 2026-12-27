"""Small synthetic controls for the sparse transfer and streamed sampler."""

import unittest
import numpy as np

from sampling import Blocks, Donors, Fan
from sample import sample, tetra_rules


def frame(masses, x):
    gas = np.zeros((len(masses), 23))
    gas[:, 0] = x
    gas[:, 8] = masses
    return dict(gas=gas, ids=list(range(len(gas))))


def two_fans():
    f = frame([3., 2.], [0.98, 0.01])
    f["gas"][:, 3:6] = [[0., 0., 0.125], [0.0625] * 3]
    f["gas"][:, 6] = [1 / 24, 1 / 384]
    f["triangles"] = np.array([0.5 * np.eye(3), np.diag([-0.5, -0.5, 0.5]), 0.25 * np.eye(3)])
    f["owner"] = np.array([0, 0, 1])
    return f


class Sampling(unittest.TestCase):
    def test_streamed_corners_and_periodic_wrap(self):
        f = two_fans()
        fan = Fan(f)
        for rule in tetra_rules():
            reference = sample(rule, f["owner"], f["triangles"], f["gas"], 8)
            for block in (1, 2):
                stream = Blocks(8, rule, block)
                actual = stream.rows(fan, 2)
                np.testing.assert_allclose(actual, reference, rtol=0., atol=1e-13)
                self.assertEqual(stream.peak_points, block * len(rule))

    def test_split_opening_drift_and_merge(self):
        d = Donors(2)
        start = frame([3., 2.], [0.98, 0.01])
        split = frame([2., 1.5, 1.5], [0.98, 0.01, 0.5])
        end = frame([1., 2., 2.], [0.02, 0.98, 0.51])
        d.transfer(start, split)
        self.assertEqual(len(d.share), 4)
        d.drift(split, end)
        # Both centroids cross a seam. The new owner shares one unit
        # of donor 0 and half a unit of donor 1 at the opening.
        np.testing.assert_allclose(d.shift[:, 0], [0.03, -0.02], rtol=0., atol=1e-14)
        f = two_fans()
        stream = Blocks(8, next(tetra_rules()), 1)
        actual = stream.rows(Fan(f), 3, d)
        f["gas"][:, 0] += [0.03, -0.02]
        reference = sample(stream.rule, f["owner"], f["triangles"], f["gas"], 8)
        mix = np.array([[1., 0.], [0., 1.], [2 / 3, 1 / 3]])
        np.testing.assert_allclose(actual, mix @ reference, rtol=0., atol=1e-13)
        merged = frame([2.5, 2.5], [0.02, 0.98])
        d.transfer(end, merged)
        f["gas"][:, 0] -= [0.03, -0.02]
        result = stream.rows(Fan(f), 2, d)
        expected = np.array([[2., 0.5], [1 / 3, 2. + 1 / 6]]) / 2.5
        np.testing.assert_allclose(result, expected @ reference, rtol=0., atol=1e-13)
        np.testing.assert_allclose([2.5, 2.5] @ result, [1., 2., 2.] @ actual, rtol=0., atol=1e-13)

    def test_invalid_fan_transfer_and_drift(self):
        f = two_fans()
        f["triangles"][0] *= -1
        with self.assertRaises(ValueError):
            Fan(f)
        d = Donors(2)
        old = frame([3., 2.], [0.8, 0.9])
        with self.assertRaises(ValueError):
            d.transfer(old, frame([3.5, 1., 0.5], [0.8, 0.9, 0.5]))
        with self.assertRaises(ValueError):
            d.drift(old, frame([3., 2.], [0.3, 0.9]))
        np.testing.assert_array_equal(d.shift, np.zeros((2, 3)))
        np.testing.assert_array_equal(d.share, np.ones(2))


if __name__ == "__main__":
    unittest.main()
