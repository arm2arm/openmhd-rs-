"""Run one method per REANA workflow with track.py and judge.py staged flat."""
import unittest
import numpy as np

from track import (BOLTZMANN, IONIZED, adjacency, budget, circular, clocks, coherence,
                   delta, distance, main_group, nearest, order, sphere, thermal)


class History(unittest.TestCase):
    def test_seam(self):
        pair = np.array([[49.9, 0., 0.], [.1, 0., 0.]])
        self.assertAlmostEqual(distance(circular(pair), np.zeros(3)), 0.)
        choice = nearest(pair, np.array([[49.99, 0., 0.], [1., 0., 0.]]), 0)
        self.assertEqual(choice["index"], 0)
        self.assertTrue(choice["mutual"])
        self.assertAlmostEqual(choice["second_gap"], .11)
        reverse = nearest(pair, np.array([[49.99, 0., 0.], [49.9, 0., 0.]]), 0)
        self.assertFalse(reverse["mutual"])

    def test_id(self):
        ids = np.array([6, 8, 5, 7], dtype=np.uint32)
        np.testing.assert_array_equal(order(ids, 5), [2, 0, 3, 1])
        for bad in (ids + 1, np.array([5, 6, 7, 7])):
            with self.assertRaises(ValueError):
                order(bad, 5)

    def test_overlap(self):
        labels = np.array([2, 2, 3, 3, 3, 1, 1, 1, 1])
        group, data = main_group(labels, np.arange(9) < 4)
        self.assertEqual((group, data["rank"], data["next_best"]), (3, 2, 2))
        a = adjacency([1, 2, 3], [3, 4])
        self.assertAlmostEqual(a["earlier_share"], 1/3)
        self.assertTrue(a["half_smaller"])
        self.assertFalse(adjacency([1], [2])["half_smaller"])

    def test_clock(self):
        a = [.2, .4, .6]
        self.assertEqual(len(clocks(a, [.2, .4001, .6], a)), 3)
        for shifted in ([.2, .6], [.2, .405, .6], [.2, .6, .4]):
            with self.assertRaises(ValueError):
                clocks(a, shifted, a)

    def test_phase(self):
        shape = (32,)*3
        x = np.broadcast_to(np.cos(np.arange(32)*2*np.pi/32)[:, None, None], shape)
        result = coherence(x, x)
        self.assertAlmostEqual(result["cross"], 1.)
        self.assertAlmostEqual(result["translated"], -1.)

    def test_edge(self):
        xyz = np.array([[0., 0., 0.], [0., .5, 0.], [1., 0., 0.]])
        m = np.array([1., 3., 1.])
        gas = dict(mass=m, momentum=np.zeros_like(xyz), place=xyz, volume=np.array([1., 1000., 1.]),
                   energy=m*np.array([1., 5., 100.])*.25*1.5*BOLTZMANN/IONIZED)
        state = dict(gas=gas, dark=dict(place=xyz, mass=m), a=.5)
        row = budget(state, thermal(state), np.zeros(3), 1.)
        self.assertEqual((row["gas"], row["dark"], row["all"]["mass"]), (5., 5., 4.))
        self.assertAlmostEqual(row["all"]["kelvin"], 4.)
        self.assertAlmostEqual(row["dense"]["share"], .25)
        gas["energy"][0] *= 3
        other = budget(state, thermal(state), np.zeros(3), 1.)
        self.assertAlmostEqual(delta(row, other)["decomposition"]["within"]["dense"], .5)

    def test_empty(self):
        state = dict(dark=dict(place=np.zeros((1, 3))))
        self.assertIsNone(sphere(dict(**state, a=1., gas={}), np.ones(3)*10))
        self.assertIsNone(nearest([], [], 0))


if __name__ == "__main__":
    unittest.main()
