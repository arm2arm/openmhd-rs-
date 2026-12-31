import math
import unittest

from cohort import centre, contrasts, describe, image, moment, nearest, relative


class Cohort(unittest.TestCase):
    def test_signed_periodic(self):
        data = dict(coarse=99., fine=2., local=98., joint=3., s62=4., s123=1.)
        row, residual = contrasts(data, True)
        self.assertEqual(row, dict(pm=3., local=-1., pm_tight=5., local_fine=1.,
                                   joint=4., interaction=2., coarse_error=-2., fine_error=1.,
                                   local_error=-3., joint_error=2., s62_error=3.))
        self.assertEqual(residual, 0)
        self.assertEqual(contrasts(data, False)[0]["coarse_error"], 98.)
        self.assertEqual(image(50.), -50.)

    def test_interaction(self):
        row, residual = contrasts(dict(coarse=0., fine=20., local=40., joint=80.), True)
        self.assertEqual((row["interaction"], residual), (20., 0.))
        self.assertEqual(row["pm_tight"], 40.)

    def test_decompose(self):
        row = moment([(3., 4., 1.), (3., 4., -1.)])
        self.assertEqual(row, dict(n=2, mean=[3., 4., 0.], bulk=5., internal=1.,
                                   total=math.sqrt(26.)))
        self.assertEqual(moment([(1., 2., 3.)])["internal"], 0.)

    def test_pool(self):
        groups = {k: moment([(v, 0., 0.)]*n) for k, v, n in [(1, 0, 3), (2, 4, 1), (3, 0, 2)]}
        row = describe(groups, [1, 2], [3])["total"]
        self.assertEqual(row["selected"]["rms"], 2.)
        self.assertEqual(row["ranks"], {1: 0., 2: 1.})
        self.assertIsNone(row["ratio"])

    def test_neighbours(self):
        p = centre([(99., 0., 0.), (1., 0., 0.)])
        self.assertEqual(p, [0., 0., 0.])
        centres = {1: p, 5: (50., 0., 0.), 4: (1., 0., 0.), 3: (99., 0., 0.)}
        self.assertEqual(nearest(centres, 1, [5, 4, 3], 2), [3, 4])

    def test_relative(self):
        a, b = [moment([(x, 0., 0.)]) for x in (-48., 49.)]
        self.assertEqual(relative(a, b, True)["vector"], [-3., 0., 0.])
        self.assertEqual(relative(a, b, False)["norm"], 97.)

    def test_invalid(self):
        for rows in ([], [(1., 0.)], [(1., math.nan, 0.)]):
            with self.assertRaises(ValueError):
                moment(rows)
        with self.assertRaises(ValueError):
            describe({}, [1], [1])


if __name__ == "__main__":
    unittest.main()
